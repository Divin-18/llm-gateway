# ⚙️ LLM Gateway Backend

FastAPI-based LLM gateway with provider fallback, rate limiting, and observability.

## ✨ Features

- Automatic provider fallback (OpenAI → Ollama)
- Redis-backed token bucket rate limiting
- OpenTelemetry distributed tracing
- Prometheus metrics
- Provider abstraction
- Graceful error handling

## 🛠️ Tech Stack

- Python
- FastAPI
- httpx
- Redis
- Docker
- OpenTelemetry
- Prometheus
- Ollama (Llama 3.2)
- OpenAI API (mocked for testing)

## 🚀 Setup

```bash
pip install -r requirements.txt
uvicorn main:app --reload
```

## API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | /chat | Send chat request |
| GET | /rate-limit-status | Check rate limit status |

## API Documentation

http://localhost:8000/docs
