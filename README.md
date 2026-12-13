# 🚀 LLM Gateway with Fallback Routing

**[Try the live demo](https://llm-gateway-blue.vercel.app/)**

AI infrastructure gateway featuring rate limiting, automatic provider failover, and observability.

## ✨ Features

- **Fallback Routing**: Automatic fallback across providers (OpenAI → Ollama)
- **Rate Limiting**: Redis-backed token bucket algorithm (per-IP)
- **Observability**: OpenTelemetry traces and Prometheus metrics
- **Frontend**: React TypeScript chat UI with live rate limit feedback

## 🛠️ Tech Stack

- **Backend**: Python, FastAPI, httpx, redis-py
- **Frontend**: React, TypeScript, Axios
- **Infrastructure**: Docker, Redis, OpenTelemetry, Prometheus
- **AI Models**: Ollama (Llama 3.2), OpenAI API (mocked for testing)

## 🚀 Quick Start

### Start Ollama

```bash
ollama run llama3.2
```

### Start Redis

```bash
docker run -d --name redis -p 6379:6379 redis:7-alpine
```

### Start Backend

```bash
cd backend
pip install -r requirements.txt
uvicorn main:app --reload
```

### Start Frontend

Open a separate terminal from the project root.

```bash
cd frontend
npm install
npm start
```

## 💡 Key Engineering Decisions

- Redis-backed rate limiting for request control
- Provider abstraction using LLMProvider ABC
- Automatic fallback for provider failures
- Centralized observability and monitoring
- Graceful error handling

## 📁 Project Structure

- backend/ - FastAPI gateway and provider routing
- frontend/ - React TypeScript chat interface

