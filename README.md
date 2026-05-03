# 🧰 MCP Multi-Server Client — Production Ready

A production-grade **Streamlit** chat application that connects to **multiple MCP servers** (remote HTTP/SSE + local stdio) simultaneously using `langchain-mcp-adapters`.

Built as a clean, extensible upgrade from the [campusx-official/mcp-client](https://github.com/campusx-official/mcp-client) tutorial repo.

---

## ✨ What's new vs the basic version

| Feature | Basic | **This repo** |
|---|---|---|
| Multi-server MCP | ✅ | ✅ |
| ENV-driven config | ❌ | ✅ Pydantic Settings |
| Structured logging (file + console) | ❌ | ✅ Rotating file handler |
| Per-server health probing | ❌ | ✅ Concurrent probe on startup |
| Graceful degradation (one server down) | ❌ | ✅ Others stay live |
| Tool retry with exponential back-off | ❌ | ✅ Configurable retries |
| Full agentic loop (multi-iteration) | ❌ | ✅ Up to 8 iterations |
| Concurrent tool execution | ❌ | ✅ asyncio.gather |
| Correct LangChain message ordering | Partial | ✅ AIMessage → ToolMessages → final |
| Tool trace (expandable in UI) | ❌ | ✅ Per-response |
| Latency display | ❌ | ✅ Per-response ms |
| Server health sidebar | ❌ | ✅ Live badges |
| Clear conversation button | ❌ | ✅ |
| Hardcoded paths | ❌ (yes) | ✅ None — all ENV |

---

## 🏗️ Project structure

```
mcp-client-pro/
├── app.py                  # Entry point — streamlit run app.py
├── .env.example            # All config options documented
├── requirements.txt
│
├── config/
│   ├── settings.py         # Pydantic v2 settings (ENV → typed attrs)
│   └── servers.py          # MCP server registry — add servers here
│
├── core/
│   ├── mcp_manager.py      # Session init, health probing, retry
│   └── agent.py            # Agentic loop, concurrent tool execution
│
├── ui/
│   └── chat_ui.py          # Streamlit UI — sidebar, chat, metadata
│
├── utils/
│   └── logger.py           # Colour console + rotating file logger
│
└── logs/
    └── mcp_client.log      # Auto-created on first run
```

---

## 🚀 Quick start

### 1. Clone & install

```bash
git clone https://github.com/YOUR_USERNAME/mcp-client-pro.git
cd mcp-client-pro

python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env — at minimum set OPENAI_API_KEY
```

### 3. Run

```bash
streamlit run app.py
```

---

## ⚙️ Adding a new MCP server

**Remote server (HTTP/SSE):**

1. Add to `.env`:
   ```
   WEATHER_SERVER_URL=https://your-server.example.com/mcp
   ```
2. Uncomment the `weather` block in `config/servers.py` — that's it.

**Local stdio server:**

1. Add to `.env`:
   ```
   MATH_SERVER_SCRIPT=/path/to/your/server/main.py
   ```
2. The `math` block in `config/servers.py` is already wired — just set the env var.

---

## 📋 Environment variables

| Variable | Default | Description |
|---|---|---|
| `OPENAI_API_KEY` | required | OpenAI API key |
| `LLM_MODEL` | `gpt-4o` | Model name |
| `LLM_TEMPERATURE` | `0.0` | Temperature |
| `LLM_MAX_TOKENS` | `4096` | Max tokens per response |
| `EXPENSE_SERVER_URL` | remote expense URL | Remote MCP server |
| `WEATHER_SERVER_URL` | — | Optional remote server |
| `CUSTOM_SERVER_URL` | — | Optional remote server |
| `MATH_SERVER_SCRIPT` | — | Path to local stdio server script |
| `TOOL_TIMEOUT_SECONDS` | `30` | Per-tool timeout |
| `MAX_RETRIES` | `2` | Retry attempts on tool failure |
| `LOG_LEVEL` | `INFO` | DEBUG / INFO / WARNING / ERROR |
| `LOG_DIR` | `logs` | Directory for log files |

---

## 🔐 Design decisions

- **Pydantic Settings** — all config is typed, validated, and fails fast if required fields are missing
- **Concurrent server probing** — all servers checked in parallel at startup; unreachable ones are excluded without blocking
- **Graceful degradation** — if 1 of 3 servers is down, the other 2 still work
- **Retry + back-off** — tools retry with 1s, 2s, 4s delays before raising
- **Correct message ordering** — `AIMessage(tool_calls)` always precedes `ToolMessage` list (LangChain requirement)
- **Agentic loop** — up to 8 tool-call iterations before forcing a summary (prevents infinite loops)
- **Rotating logs** — 5MB × 3 backups, DEBUG to file, INFO to console

---

## 🤝 Contributing

PRs welcome. Please:
- Use type hints on all functions
- Run `ruff check .` before submitting
- Add a docstring to any new module
- Keep secrets out of committed files
