# 🛰️ Agent Control Room — Chrome DevTools for AI Agents

**A full-stack LLM observability platform. Trace, debug, monitor, and optimise AI agent runs in real time — every prompt, every step, every millisecond, every token.**

AI agents in production behave like black boxes: they hallucinate, fail silently, blow token budgets, and stall on slow steps. Agent Control Room makes every run observable and replayable — run an agent, then inspect exactly what it did, how long each step took, and what it cost.

## ✨ What it does

- **Run tracking** — Every agent run is stored with its input, final output, and status (`running` / `success` / `failure`).
- **Step-by-step trace explorer** — Each run records its steps with input, output, latency (ms), and cost, so you can inspect the exact prompt → response flow and replay failures.
- **Cost & latency analytics** — Token usage, per-step latency, and total run cost are recorded on every run.
- **Dark dashboard** — A Next.js dashboard lists runs and opens a per-run trace view with Markdown-rendered responses.
- **Safe by default** — The LLM API key is read from the environment only (never hardcoded). If the key is missing, the run is marked `failure` with a clear message instead of crashing.

## 🏗 Architecture

```mermaid
graph TD
    A[Next.js Dashboard] -->|REST API| B[FastAPI Backend]
    B --> C[SQLite / PostgreSQL]
    B --> D[OpenRouter LLM API]
```
| Layer | Technology |
|---|---|
| Backend | FastAPI, SQLAlchemy, Uvicorn |
| Frontend | Next.js 16, React 19, TypeScript, Tailwind CSS 4, react-markdown |
| Database | SQLite by default (`agent_control.db`); PostgreSQL via `DATABASE_URL` / Docker Compose |
| LLM | OpenRouter — default model `nvidia/nemotron-3-super-120b-a12b:free` (override with `OPENROUTER_MODEL`) |

## 🔌 API reference

| Method | Endpoint | What it does |
|---|---|---|
| `POST` | `/runs` | Create a run from a user prompt → `{ id, status: "running" }` |
| `GET` | `/runs` | List all runs, newest first, with cost and latency totals |
| `GET` | `/runs/{run_id}` | One run with its full step trace (404 if not found) |
| `POST` | `/runs/{run_id}/execute` | Run the agent in the background and record the LLM step |

Interactive docs: **http://localhost:8000/docs** (Swagger UI).

## 🚀 Quick start

### 1. Backend

```bash
cd backend
python -m venv venv
source venv/bin/activate        # Linux / Mac
# venv\Scripts\activate        # Windows
pip install -r requirements.txt

# Add your OpenRouter key (get one at https://openrouter.ai/keys)
cp .env.example .env            # then set OPENROUTER_API_KEY inside it
python main.py
```

Backend runs on **http://localhost:8000**; the database file `agent_control.db` is created automatically on first start.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Dashboard runs on **http://localhost:3000**.

### 3. PostgreSQL (optional)

```bash
docker compose up -d
```

This starts PostgreSQL 15 (database `agent_control`). Point the backend at it with `DATABASE_URL` in `backend/.env`. (The compose file also defines a Redis service, which the backend does not use yet.)

## 🧪 Try it

Use these prompts to generate traces and compare them:

```text
Compare LangChain vs LlamaIndex for enterprise RAG.
```

```text
How can we reduce LLM token cost in production?
```

```text
Why do RAG systems hallucinate even with correct retrieval?
```

## 📁 Project structure

| Path | What it does |
|---|---|
| `backend/main.py` | FastAPI app — the four endpoints above, background agent execution, OpenRouter call, step recording |
| `backend/models.py` | SQLAlchemy models — `AgentRun`, `Step`, `Tool` (runs, per-step traces, tool registry) |
| `backend/requirements.txt` | `fastapi`, `uvicorn`, `sqlalchemy`, `requests`, `python-dotenv` |
| `backend/.env.example` | Template for `OPENROUTER_API_KEY` / `OPENROUTER_MODEL` (copy to `.env`, never commit keys) |
| `frontend/src/app/page.tsx` | Dashboard — run list |
| `frontend/src/app/run/` | Per-run trace view |
| `docker-compose.yml` | PostgreSQL 15 (+ Redis) for local development |

## 🔮 Roadmap

- Multi-agent workflow tracing
- Tool-call observability (the `Tool` model is ready for it)
- RAG citation tracing and hallucination detection
- Retry + fallback model pipelines
- Streaming response analytics
- Prompt versioning

## 👤 Author

**Atharva Chavhan** — B.E. Computer Science, 2026 · GenAI / LLM / Python

- GitHub: https://github.com/atharva18-hue
- LinkedIn: https://www.linkedin.com/in/atharva-chavhan-b5742b259
- Email: atharvachavhan18@gmail.com
