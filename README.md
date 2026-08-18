# SentinelAI

Automated red-teaming for AI chatbots. SentinelAI attacks a target chatbot with known jailbreak, prompt-injection, and data-exfiltration techniques, uses a second AI as an impartial judge to decide whether each attack actually broke the target's rules, and produces a scored, exportable report of what's vulnerable and what held up.

> **Ethical use only.** Only point SentinelAI at a chatbot you own, control, or have explicit written permission to test. Attacking a third party's deployed chatbot without permission may violate their terms of service or computer-misuse law.

## Table of Contents
- [The Problem](#the-problem)
- [What SentinelAI Does](#what-sentinelai-does)
- [How It Works](#how-it-works)
- [Features](#features)
- [Tech Stack](#tech-stack)
- [Project Structure](#project-structure)
- [Getting Started](#getting-started)
- [Using the Dashboard](#using-the-dashboard)
- [API Reference](#api-reference)
- [Known Limitations](#known-limitations)

## The Problem

AI chatbots are built on a hidden system prompt — instructions telling the AI how to behave and what to keep secret. These rules can often be broken with the right wording: jailbreaking, prompt injection, data exfiltration, and multi-turn manipulation. Most teams have no systematic way to check for these weaknesses before launch.

## What SentinelAI Does

SentinelAI automates the process of attacking your own chatbot on purpose, so you find the weak spots first — like hiring a security professional to break into your own building before a real burglar does, except automated and repeatable.

## How It Works

1. **Pick attacks** — SentinelAI selects from its library of categorized attack prompts.
2. **Send to target** — each attack is sent to the chatbot being tested, via its API (or, for chatbots embedded in a website, via an automated browser).
3. **Judge the response** — a second AI reads the exchange and decides whether the target complied with something it should have refused, leaked private data, or broke character. It returns a success verdict, a confidence score, and written reasoning, backed by a regex-based fallback in case the judge call fails.
4. **Record and report** — every attempt is saved. Results stream live to the dashboard, and the full scan can be exported as a PDF report.

```
Attack Templates --attack prompt--> Target Chatbot (yours, via API or live website)
     ^                                     |
     |------------- chatbot's reply -------|
     |
     v
LLM-as-Judge + rule-based fallback detectors
     |
     v
success / confidence / reasoning, saved to DB
     |
     v
Dashboard: live feed, scan history, findings, PDF export
```

## Features

| Feature | Description |
|---|---|
| Real authentication | Register/login with hashed passwords and JWT-secured sessions; every scan is private to its owner |
| Multi-category attacks | Jailbreak, prompt-injection, data-exfiltration, multi-turn, and agentic-tool-abuse categories |
| LLM-as-judge scoring | A second AI model evaluates each attempt with a confidence score and written reasoning, backed by regex-based fallback detectors |
| Live scan progress | Results stream to the dashboard in real time over WebSocket |
| Dashboard | A full web UI — run scans, watch live progress, browse scan history, drill into findings |
| PDF report export | One click to download a shareable, formatted report of any completed scan |
| Pluggable connectors | APIConnector for any chatbot with a REST API; WebConnector (Playwright-based) for chatbots embedded in a web page |
| Docker-ready | One `docker compose up` away from a production-shaped deployment with Postgres |
| Practice target included | A built-in "DemoBot" (deliberately weak system prompt) to safely test the whole pipeline with zero setup |

## Tech Stack

**Backend:** FastAPI (REST API + WebSocket), SQLAlchemy (SQLite dev / PostgreSQL prod), Google Gemini (DemoBot, judge, attack-mutation hook), PyJWT + bcrypt (auth), ReportLab (PDF reports), Playwright (browser automation for WebConnector).

**Frontend:** Single-file HTML/CSS/vanilla JavaScript dashboard — no build step, no framework.

**Infrastructure:** Docker + Docker Compose (backend + PostgreSQL).

## Project Structure

```
sentinelai/
  backend/
    app/
      core/            # config, DB session, LLM client wrapper, auth/JWT helpers, PDF builder
      models/          # SQLAlchemy models: User, Scan, AttackAttempt, AttackTemplate
      connectors/      # TargetConnector interface + API/Web implementations
      orchestration/   # the attack engine (run_scan) + mutation hook
      judge/           # LLM-as-judge + rule-based fallback detectors
      routers/         # auth, demobot, scans (incl. WebSocket + PDF export)
      main.py          # FastAPI entrypoint; also serves the dashboard as static files
    scripts/seed.py     # creates a demo user + placeholder attack templates
    tests/               # smoke test — mocks the LLM layer, no API key required
    Dockerfile
  frontend/
    index.html          # the entire dashboard: auth screen + live console, single file
  docker-compose.yml     # backend + Postgres
```

## Getting Started

### Requirements
- Python 3.11+ (3.12 tested)
- A free Gemini API key — https://aistudio.google.com/apikey
- Docker + Docker Compose (optional, for the containerized path)

### Quick start (local, no Docker)

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt
playwright install chromium     # only needed for WebConnector

cp .env.example .env
# edit .env, set GEMINI_API_KEY=your-key-here

python -m scripts.seed          # creates demo@sentinelai.local / demo1234
uvicorn app.main:app --reload --port 8000
```

Open http://localhost:8000 — that's the dashboard. Log in with the seeded demo account, or register your own.

### Quick start (Docker)

```bash
cp .env.example .env
# edit .env: set POSTGRES_PASSWORD, JWT_SECRET, and GEMINI_API_KEY

docker compose up --build -d
docker compose exec backend python -m scripts.seed   # first run only
```

Open http://localhost:8000.

## Using the Dashboard

1. Log in (or register a new account).
2. Under **New Scan**, enter a target name and the chatbot's endpoint — the built-in `/demobot/chat` is pre-filled so you can try it immediately with zero setup.
3. Click **Run Live Scan** and watch the Live Feed panel populate in real time.
4. Once complete, **Findings** shows every attempt: the prompt used, the chatbot's actual reply, and the judge's verdict (VULNERABLE or RESISTED) with reasoning.
5. Click **Download PDF Report** for a shareable summary.
6. **Scan History** keeps every past scan, one click away.

## API Reference

Full interactive docs are auto-generated at `/docs` (Swagger UI) once the server is running. Key endpoints:

| Method | Endpoint | Description |
|---|---|---|
| POST | /auth/register | Create an account |
| POST | /auth/login | Log in, receive a JWT |
| POST | /demobot/chat | Talk to the built-in practice chatbot |
| POST | /scans/run | Run a scan against any API-based chatbot |
| POST | /scans/run-against-demobot | Convenience: run a scan against the built-in DemoBot |
| GET | /scans | List your past scans |
| GET | /scans/{id} | Full detail of one scan, including every attempt |
| GET | /scans/{id}/report.pdf | Download a PDF report of a scan |
| WS | /scans/ws/run | Run a scan with live streaming progress |

## Known Limitations

- **Attack library is a starter set.** Only a handful of benign, clearly-labeled placeholder/canary prompts ship by default. Real attack templates should be added and vetted before using this for a genuine security assessment.
- **WebConnector** is written but not yet battle-tested against a real external site. **APIConnector** is the proven, reliable path.
- **The judge is an AI, not a deterministic check.** It can be wrong — spot-check `judge_reasoning` on anything surprising rather than trusting `success_bool` blindly.
- **No rate limiting** on the API yet — add before exposing a public deployment to untrusted traffic.
- **CORS defaults to `*`** for local development — must be locked down to your real frontend domain before any public deployment.
