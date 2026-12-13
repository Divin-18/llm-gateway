import os
from contextvars import ContextVar
from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel, Field
import httpx
import redis.asyncio as redis
from abc import ABC, abstractmethod
from typing import Optional
import time
from fastapi.middleware.cors import CORSMiddleware

# OpenTelemetry Setup
from opentelemetry import trace, metrics
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.exporter.prometheus import PrometheusMetricReader
from prometheus_client import start_http_server

# Initialize Tracing
trace.set_tracer_provider(TracerProvider())
tracer = trace.get_tracer(__name__)
# Add console exporter for local debugging (replace with OTLP in prod)
trace.get_tracer_provider().add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))

# Initialize Metrics
reader = PrometheusMetricReader()
metrics.set_meter_provider(MeterProvider(metric_readers=[reader]))
meter = metrics.get_meter(__name__)
# Start Prometheus endpoint on port 9090
HOSTED = os.getenv("RENDER") == "true"
if not HOSTED:
    start_http_server(9090)

# Create custom metrics
request_counter = meter.create_counter(
    "llm_gateway_requests_total",
    description="Total LLM gateway requests"
)
error_counter = meter.create_counter(
    "llm_gateway_errors_total", 
    description="Total LLM gateway errors"
)
provider_usage_counter = meter.create_counter(
    "llm_provider_usage_total",
    description="Requests per provider"
)
latency_histogram = meter.create_histogram(
    "llm_request_duration_seconds",
    description="Request latency in seconds"
)

app = FastAPI(title="LLM Gateway")
FastAPIInstrumentor.instrument_app(app)  # Auto-instrument FastAPI


app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "https://llm-gateway-blue.vercel.app"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Redis & Rate Limit Config (same as before)
redis_client = redis.from_url(
    os.environ["REDIS_URL"] if HOSTED else os.getenv("REDIS_URL", "redis://localhost:6379"),
    decode_responses=True, socket_connect_timeout=5, socket_timeout=5
)
RATE_LIMIT_MAX = 5
RATE_LIMIT_WINDOW = 60

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)

# --- PROVIDERS (Same as Phase 3) ---
class LLMProvider(ABC):
    @abstractmethod
    async def chat(self, message: str) -> str: pass
    @property
    @abstractmethod
    def name(self) -> str: pass

class OllamaProvider(LLMProvider):
    @property
    def name(self) -> str: return "ollama"
    async def chat(self, message: str) -> str:
        async with httpx.AsyncClient(timeout=60.0) as client:
            response = await client.post(
                "http://localhost:11434/api/chat",
                json={"model": "llama3.2", "messages": [{"role": "user", "content": message}], "stream": False}
            )
            response.raise_for_status()
            return response.json()["message"]["content"]

class MockOpenAIProvider(LLMProvider):
    @property
    def name(self) -> str: return "openai-mock"
    async def chat(self, message: str) -> str:
        raise httpx.HTTPStatusError("Service Unavailable", request=None, response=httpx.Response(503))

# --- FALLBACK ROUTER WITH TRACING ---
class FallbackRouter:
    def __init__(self, providers: list[LLMProvider]):
        self.providers = providers
    
    async def route(self, message: str) -> tuple[str, str]:
        last_error = None
        with tracer.start_as_current_span("fallback_routing") as span:
            span.set_attribute("message_length", len(message))
            
            for i, provider in enumerate(self.providers):
                with tracer.start_as_current_span(f"try_provider_{provider.name}") as child_span:
                    child_span.set_attribute("provider", provider.name)
                    child_span.set_attribute("attempt", i + 1)
                    
                    try:
                        print(f"[FallbackRouter] Trying: {provider.name}")
                        response = await provider.chat(message)
                        
                        # Record success metrics
                        provider_usage_counter.add(1, {"provider": provider.name})
                        child_span.set_attribute("success", True)
                        print(f"[FallbackRouter] Success: {provider.name}")
                        return response, provider.name
                        
                    except Exception as e:
                        last_error = e
                        error_counter.add(1, {"provider": provider.name, "error_type": type(e).__name__})
                        child_span.set_attribute("success", False)
                        child_span.set_attribute("error", str(e))
                        child_span.record_exception(e)
                        print(f"[FallbackRouter] Failed {provider.name}: {type(e).__name__}")
                        continue
            
            span.set_attribute("all_providers_failed", True)
            raise HTTPException(status_code=502, detail="All providers failed")

served_model = ContextVar("served_model", default=None)


class GroqProvider(LLMProvider):
    name = "groq"
    model = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b")

    async def chat(self, message: str) -> str:
        async with httpx.AsyncClient(timeout=30) as client:
            models = dict.fromkeys([self.model,
                                    "openai/gpt-oss-20b", "openai/gpt-oss-120b"])
            for model in models:
                result = await client.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": "Bearer " + os.environ["GROQ_API_KEY"]},
                    json={"model": model, "max_completion_tokens": 2048,
                          **({"reasoning_effort": "low"} if model.startswith("openai/gpt-oss-") else {}),
                          "messages": [{"role": "user", "content": message}]},
                )
                if result.is_error:
                    try:
                        code = str(result.json()["error"]["code"])
                    except (ValueError, KeyError, TypeError):
                        code = "unknown"
                    safe_code = code if code.replace("_", "").isalnum() and len(code) < 50 else "unknown"
                    print(f"Groq model={model} status={result.status_code} code={safe_code}", flush=True)
                    if result.status_code == 404 or code in {
                        "model_not_found", "model_decommissioned", "model_permission_blocked"
                    }:
                        continue
                result.raise_for_status()
                choices = result.json().get("choices") or []
                choice = choices[0] if choices else {}
                reply = (choice.get("message") or {}).get("content")
                if not isinstance(reply, str) or not reply.strip() or choice.get("finish_reason") == "length":
                    print(f"Groq empty or truncated reply from {model}", flush=True)
                    continue
                served_model.set(model)
                print(f"Groq served model={model}", flush=True)
                return reply
            raise RuntimeError("No configured Groq model available")


router = FallbackRouter(
    [GroqProvider()] if HOSTED else [MockOpenAIProvider(), OllamaProvider()]
)


@app.get("/health")
async def health():
    return {"status": "ok", "chat_configured": not HOSTED or bool(os.getenv("GROQ_API_KEY"))}


# --- INSTRUMENTED ENDPOINT ---
@app.post("/chat")
async def chat(request: Request, body: ChatRequest):
    if HOSTED and not os.getenv("GROQ_API_KEY"):
        raise HTTPException(status_code=503, detail="Chat provider is not configured yet")
    start_time = time.time()
    request_counter.add(1, {"endpoint": "/chat"})
    
    with tracer.start_as_current_span("handle_chat_request") as span:
        span.set_attribute("client_ip", request.client.host)
        
        # Rate limiting (same as Phase 2)
        client_ip = request.client.host
        rate_key = f"ratelimit:{client_ip}"
        async with redis_client.pipeline() as pipe:
            pipe.incr(rate_key)
            pipe.expire(rate_key, RATE_LIMIT_WINDOW, nx=True)
            results = await pipe.execute()
        
        if results[0] > RATE_LIMIT_MAX:
            error_counter.add(1, {"reason": "rate_limit"})
            raise HTTPException(status_code=429, detail="Rate limit exceeded")
        
        # Fallback routing
        try:
            response, used_provider = await router.route(body.message)
            
            # Record latency
            duration = time.time() - start_time
            latency_histogram.record(duration, {"provider": used_provider})
            span.set_attribute("used_provider", used_provider)
            span.set_attribute("duration_seconds", duration)
            
            return {"response": response, "provider_used": used_provider,
                    "model": served_model.get() if used_provider == "groq" else "llama3.2"}
            
        except HTTPException as e:
            error_counter.add(1, {"reason": "http_exception", "status": e.status_code})
            raise
        except Exception as e:
            error_counter.add(1, {"reason": "unexpected"})
            raise HTTPException(status_code=502, detail=str(e))

@app.get("/rate-limit-status")
async def rate_limit_status(request: Request):
    client_ip = request.client.host
    rate_key = f"ratelimit:{client_ip}"
    
    current = await redis_client.get(rate_key)
    ttl = await redis_client.ttl(rate_key)
    
    remaining = max(0, RATE_LIMIT_MAX - int(current or 0))
    reset_at = time.time() + max(0, ttl)
    
    return {"remaining": remaining, "reset_at": reset_at}