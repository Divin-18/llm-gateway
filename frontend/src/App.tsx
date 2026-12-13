
import React, { useState, useEffect, useCallback } from "react";
import axios from "axios";
import ReactMarkdown from "react-markdown";
import { formatDistanceToNow } from "date-fns/formatDistanceToNow";

interface Message {
  role: "user" | "assistant";
  content: string;
  provider?: string;
  model?: string;
  fallback?: boolean;
  failedProvider?: string;
  responseTime?: number;
  timestamp: Date;
}

interface RateLimitInfo {
  remaining: number;
  resetAt: Date;
}

const API_BASE = (process.env.REACT_APP_API_URL || "http://localhost:8000").replace(/\/+$/, "");
const API_URL = API_BASE + "/chat";
const RATE_LIMIT_URL = API_BASE + "/rate-limit-status";

const RATE_LIMIT_MAX = 5;

const PROVIDER_MODELS: Record<string, string> = {
  ollama: "llama3.2",
  "openai-mock": "Mock Model",
};

function App() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const [rateLimitInfo, setRateLimitInfo] =
    useState<RateLimitInfo | null>(null);

  const [countdown, setCountdown] = useState(0);

  // Fetch rate limit status
  const checkRateLimit = useCallback(async () => {
    try {
      const res = await axios.get(RATE_LIMIT_URL);

      const resetAt = new Date(res.data.reset_at * 1000);

      setRateLimitInfo({
        remaining: res.data.remaining,
        resetAt,
      });

      setCountdown(
        Math.max(
          0,
          Math.ceil((resetAt.getTime() - Date.now()) / 1000)
        )
      );
    } catch {
      // Keep previous rate limit information
    }
  }, []);

  // Refresh rate limit status
  useEffect(() => {
    checkRateLimit();

    const interval = setInterval(checkRateLimit, 10000);

    return () => clearInterval(interval);
  }, [checkRateLimit]);

  // Live refill countdown
  useEffect(() => {
    if (!rateLimitInfo) return;

    const interval = setInterval(() => {
      const seconds = Math.max(
        0,
        Math.ceil(
          (rateLimitInfo.resetAt.getTime() - Date.now()) / 1000
        )
      );

      setCountdown(seconds);

      if (
        seconds === 0 &&
        rateLimitInfo.remaining < RATE_LIMIT_MAX
      ) {
        checkRateLimit();
      }
    }, 1000);

    return () => clearInterval(interval);
  }, [rateLimitInfo, checkRateLimit]);

  const sendMessage = async () => {
    if (
      !input.trim() ||
      loading ||
      rateLimitInfo?.remaining === 0
    ) return;

    const userMsg: Message = {
      role: "user",
      content: input,
      timestamp: new Date(),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    const startTime = performance.now();

    try {
      const res = await axios.post(API_URL, {
        message: userMsg.content,
      });

      const provider = res.data.provider_used;

      const assistantMsg: Message = {
        role: "assistant",
        content: res.data.response,
        provider,
        model: res.data.model || PROVIDER_MODELS[provider] || "Unknown",
        fallback: provider === "ollama",
        failedProvider:
          provider === "ollama" ? "openai-mock" : undefined,
        responseTime:
          (performance.now() - startTime) / 1000,
        timestamp: new Date(),
      };

      setMessages((prev) => [...prev, assistantMsg]);

    } catch (error: any) {
      let errorMsg = "Request failed";

      if (error.response?.status === 429) {
        errorMsg = "Rate limit reached. Wait for the next refill.";
      } else if (error.response?.status === 502) {
        errorMsg = "All AI providers failed. Please try later.";
      }

      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: errorMsg,
          timestamp: new Date(),
        },
      ]);
    } finally {
      await checkRateLimit();
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col ml-">

      {/* Header */}
      <header className="bg-white shadow-sm p-4 flex justify-between items-center">
        <h1 className="text-xl font-bold text-indigo-600">
          LLM Gateway with Fallback Routing
        </h1>

        {rateLimitInfo && (
          <div
            className={`px-3 py-1 rounded-full text-sm font-medium ${
              rateLimitInfo.remaining > 2
                ? "bg-green-100 text-green-800"
                : "bg-red-100 text-red-800"
            }`}
          >
            {rateLimitInfo.remaining}/{RATE_LIMIT_MAX} requests left
            {" • "}
            {rateLimitInfo.remaining === RATE_LIMIT_MAX
              ? "Fully available"
              : `Refill in ${countdown}s`}
          </div>
        )}
      </header>

      {/* Chat Messages */}
      <main className="flex-1 overflow-y-auto p-4 space-y-4 max-w-3xl mx-auto w-full">
        {messages.map((msg, i) => (
          <div
            key={i}
            className={`flex ${
              msg.role === "user"
                ? "justify-end"
                : "justify-start"
            }`}
          >
            <div
              className={`max-w-[80%] rounded-lg p-3 ${
                msg.role === "user"
                  ? "bg-indigo-600 text-white"
                  : "bg-white border border-gray-200 text-gray-800"
              }`}
            >
              {msg.role === "assistant" ? (
                <ReactMarkdown>
                  {msg.content}
                </ReactMarkdown>
              ) : (
                <p>{msg.content}</p>
              )}

              {/* Provider Details */}
              {msg.provider && (
                <div className="mt-2 text-xs opacity-70">

                  <div className="text-green-600">
                    ✓ {msg.provider} ({msg.model})
                  </div>

                  {msg.failedProvider && (
                    <div className="text-red-600">
                      ✕ {msg.failedProvider} — Failed
                    </div>
                  )}

                  <div>
                    {msg.fallback ? "Fallback used • " : ""}
                    {msg.responseTime?.toFixed(2)}s
                  </div>

                </div>
              )}

              <div className="mt-1 text-[10px] opacity-50 text-right">
                {formatDistanceToNow(msg.timestamp, {
                  addSuffix: true,
                })}
              </div>
            </div>
          </div>
        ))}

        {loading && (
          <div className="flex justify-start">
            <div className="bg-white border border-gray-200 rounded-lg p-3 text-gray-500">
              Thinking...
            </div>
          </div>
        )}
      </main>

      {/* Input Area */}
      <footer className="bg-white border-t p-4">
        <div className="max-w-3xl mx-auto flex gap-2">
          <input
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) =>
              e.key === "Enter" && sendMessage()
            }
            placeholder={
              rateLimitInfo?.remaining === 0
                ? `Retry in ${countdown}s`
                : "Ask anything..."
            }
            disabled={
              loading || rateLimitInfo?.remaining === 0
            }
            className="flex-1 px-4 py-2 border rounded-lg focus:ring-2 focus:ring-indigo-500 outline-none disabled:bg-gray-100"
          />

          <button
            onClick={sendMessage}
            disabled={
              loading ||
              !input.trim() ||
              rateLimitInfo?.remaining === 0
            }
            className="px-6 py-2 bg-indigo-600 text-white rounded-lg hover:bg-indigo-700 disabled:opacity-50 transition-colors"
          >
            Send
          </button>
        </div>
      </footer>
    </div>
  );
}

export default App;
