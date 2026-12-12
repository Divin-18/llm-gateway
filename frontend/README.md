# 💬 LLM Gateway Chat UI

React TypeScript chat interface for the LLM Gateway API.

## ✨ Features

- Clean chat interface with Markdown rendering
- Live rate limit counter with reset timer
- AI provider badge (Ollama/OpenAI)
- Provider transparency
- Error-specific messaging

## 🛠️ Tech Stack

- React 18
- TypeScript
- Axios
- ReactMarkdown
- date-fns

## 🚀 Setup

```bash
npm install
npm start
```

Ensure the backend is running on port 8000.

Open http://localhost:3000

## 🔗 Backend Integration

- Chat API: http://localhost:8000/chat
- Rate Limit Status: http://localhost:8000/rate-limit-status
