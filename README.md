# Orchestra AI Agent

A **multi-agent** LangChain app. One parent agent (the "orchestra") reads your question and hands it to the right specialist child agent:

- the **Calculator Agent** for maths, such as *"15% of 240"* or *"(12 + 8) * 3"*;
- the **Currency Converter Agent** for exchange rates, such as *"Convert 100 USD to INR"*.

It can also combine both, as in *"Convert 100 USD to INR and calculate 18% of the converted amount"*. The models decide **what** to do. Python tools do the arithmetic and fetch real exchange rates, so numbers are never guessed. You can chat with it in the **browser** (FastAPI) or in the **terminal**.

## How it works

```
Your question
     │
     ▼
Orchestra agent (parent)                      agents/orchestra_agent.py
     │  works out the intent and picks a child agent
     │  (both, one after the other, if the task needs both)
     │
     ├──► calculator_agent_tool ──► Calculator Agent (child)
     │                                 │  calculate / evaluate_expression / calculate_average
     │                                 ▼
     │                              exact result (plain Python)
     │
     └──► currency_convertor_agent_tool ──► Currency Converter Agent (child)
                                       │  convert_currency
                                       ▼
                                    Frankfurter API (free, no key)
     │
     ▼
Parent combines the child answers ──► browser chat or terminal
```

Each child agent is wrapped as a LangChain **tool** (`tools/*_agent_tool.py`). To the parent, a child agent is just another tool it can call with a plain-language `query`. The child runs its own agent loop with its own tools and system prompt, and returns its final answer as text.

| Part | Technology |
|---|---|
| Agents | LangChain 1.x `create_agent` (LangGraph underneath): 1 parent + 2 children |
| LLM | Groq (default), OpenRouter, Hugging Face or Ollama, all OpenAI-compatible (`config.py`). All three agents use the same model |
| Exchange rates | [Frankfurter API](https://frankfurter.dev): free, no API key. Reference rates from the European Central Bank and other central banks, updated on working days |
| Browser UI | FastAPI + Jinja2 template (`web.py`, `templates/index.html`) |
| Terminal UI | `rich` (panels, Markdown, spinner) |

## The agents and their tools

### Orchestra agent (parent)

`agents/orchestra_agent.py`, system prompt `SYSTEM_PROMPT` in `prompts.py`.

| Tool | Hands the question to |
|---|---|
| `calculator_agent_tool(query)` | Calculator Agent |
| `currency_convertor_agent_tool(query)` | Currency Converter Agent |

Its prompt tells it to:
- route maths to the Calculator Agent, and conversions or exchange rates to the Currency Converter Agent;
- for a request that needs both, run them in order when one needs the other's result (convert first, then calculate on the converted amount), and combine the answers;
- never calculate or invent exchange rates itself;
- pass a child's clarifying question back to you, and report a child's error instead of hiding it.

### Calculator Agent (child)

`agents/calculator_agent.py`, tools in `tools/calculator_tool.py`, prompt `SYSTEM_PROMPT_FOR_CALCULATOR_AGENT`.

| Tool | Does |
|---|---|
| `calculate` | One operation: add, subtract, multiply, divide, modulus, power, square_root, percentage |
| `evaluate_expression` | A whole expression with brackets and BODMAS, e.g. `(12 + 8) * 3 - 4 / 2`. Accepts `×`, `÷` and `^`. Parses the arithmetic safely and **never runs code** (no `eval()`) |
| `calculate_average` | Average of 1 to 100 numbers |

Expressions can be up to 200 characters and powers up to 1000. Division by zero, square roots of negative numbers and overflow come back as clear errors. Results have no floating-point noise (`0.1 + 0.2` gives `0.3`).

### Currency Converter Agent (child)

`agents/currency_convertor_agent.py`, tool in `tools/currency_convertor_tool.py`, prompt `SYSTEM_PROMPT_FOR_CURRENCY_CONVERTOR_AGENT`.

`convert_currency(amount, from_currency, to_currency, date=None)`:
- `amount` must be greater than zero. Uses `Decimal` and rounds the result to 2 decimal places.
- Three-letter ISO codes (`USD`, `INR`, `EUR`, ...), lower case accepted.
- `date` (optional, `YYYY-MM-DD`) gives a historical rate; without it, the latest rate.
- Returns the original amount, converted amount, exchange rate, rate date and source.

These are **reference rates**: banks and transfer services add their own margin.

## Setup (once, in cmd)

```cmd
cd /d C:\Users\KartikSarraf\python-projects\orchestrator
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
notepad .env
```

In `.env`, set at least:

```
GROQ_API_KEY=<your free key from console.groq.com>
```

Optionally add `MODEL=` (see [Models and limits](#models-and-limits)). There's no `.env.example` in this folder, so create `.env` yourself.

Use Python 3.11–3.13. Python 3.15 on this laptop has a broken pip, so don't create the venv with it.

## Run

### Browser chat (FastAPI)

```cmd
cd /d C:\Users\KartikSarraf\python-projects\orchestrator
.venv\Scripts\python.exe -m uvicorn web:app --port 8000
```

Then open http://127.0.0.1:8000.
- Click **New chat** to clear the page.
- Press Ctrl+C in cmd to stop the server.
- If port 8000 is already in use by another agent, use `--port 8001`.

| Endpoint | Purpose |
|---|---|
| `GET /` | Chat page (`templates/index.html`) |
| `POST /api/chat` | `{session_id, message}` → `{answer}` (or `{error}`) |
| `POST /api/reset` | `{session_id}` → clears that chat |
| `GET /api/info` | Model in use |
| `GET /docs` | FastAPI's interactive API docs |

### Terminal

```cmd
cd /d C:\Users\KartikSarraf\python-projects\orchestrator
.venv\Scripts\python.exe main.py
```

Type `exit` to quit.

### Example questions

| Question | Goes to |
|---|---|
| `15% of 240` | Calculator Agent |
| `(12 + 8) * 3 - 4 / 2` | Calculator Agent |
| `average of 4, 8, 15, 16, 23, 42` | Calculator Agent |
| `Convert 100 USD to INR` | Currency Converter Agent |
| `50 EUR to GBP on 2025-01-15` | Currency Converter Agent |
| `Convert 100 USD to INR and calculate 18% of the converted amount` | Currency Converter Agent, then Calculator Agent |

## Current limitations

- **No memory between questions.** Each message is sent to the parent on its own (`main.py` and `web.py` don't pass earlier messages), so follow-ups like "now double it" or "and in euros?" don't work. Put everything in one question. (`MAX_HISTORY` is defined in `main.py` but not used yet.)
- **Each question uses several model calls.** The parent calls the model, each child agent it uses calls the model again (often twice: once to pick a tool, once to answer), and then the parent writes the final answer. A combined question can use 5 or more calls, so the free token limit runs out faster than with the single agents.
- **A fresh child agent per call.** `calculator_agent_tool` and `currency_convertor_agent_tool` build a new child agent every time they're called, each with its own rate limiter. Request pacing therefore isn't shared across the parent and children, and bursts can hit Groq's per-minute limit.
- **Dollar signs may disappear.** `clean_answer` in `main.py` strips `$...$` (meant for LaTeX maths), so an answer like "$100 is about $120" can lose its `$` signs. The currency agent usually writes ISO codes (`USD`), so this rarely shows.
- **Only two specialists.** Questions outside maths and currency conversion have no child agent to go to; the parent should say so.

## Models and limits

Default: Groq `qwen/qwen3.8-27b`. Also good: `openai/gpt-oss-20b`, `openai/gpt-oss-120b`. Set `MODEL=` in `.env`, or run `set MODEL=openai/gpt-oss-20b` in cmd for one session. The parent and both children use the same model.

Groq's free tier allows 200,000 tokens per day **per model**, shared with everything else that uses the same key (your other agents too). Because every question goes through two or three agents, this app uses tokens faster than the calculator or currency agent alone. If you see "Today's free token limit for this model is used up", switch model or wait.

The Frankfurter API needs internet access but no key.

## Settings (`.env`)

| Setting | Default | Purpose |
|---|---|---|
| `PROVIDER` | groq | `groq`, `openrouter`, `huggingface` or `ollama` |
| `MODEL` | provider default | Model id (used by all three agents) |
| `GROQ_API_KEY` / `OPENROUTER_API_KEY` / `HF_TOKEN` | | Key for your provider |
| `REQUESTS_PER_MINUTE` | 12 on Groq | Request pacing (per agent instance) |
| `MAX_OUTPUT_TOKENS` | 900 (Qwen on Groq), 3000 (gpt-oss) | Answer length cap |
| `REASONING_EFFORT` | medium (gpt-oss) | `low` is faster |
| `BASE_URL` | | Point at any other OpenAI-compatible server |

For Ollama, also run `uv pip install --python .venv\Scripts\python.exe langchain-ollama`.

## Troubleshooting

| Message | What to do |
|---|---|
| `Today's free token limit for this model is used up` | Switch model (`MODEL=openai/gpt-oss-20b`) or wait until the limit resets |
| `Too many requests this minute` | Wait a few seconds and ask again. Combined questions make several calls in a row |
| `The API key was rejected` | Check `GROQ_API_KEY` in `.env` |
| `GROQ_API_KEY is not set` | Create `.env` in this folder and add your key |
| `tool call validation failed` | The free model sent a malformed tool call. Ask again, or switch model |
| `Currency API error: ... 404` or `422` | A currency code isn't supported, or there's no rate for that date. Check the code (for example `INR`, not `RS`) |
| `Currency API error: ... ConnectionError / Timeout` | No internet access to `api.frankfurter.dev` |
| The answer ignores your previous question | Expected: there's no conversation memory yet. Repeat the details in one question |
| Browser page doesn't load | Check that the uvicorn command is still running and that you opened the same port |
| `[Errno 10048] ... address already in use` | Another app uses port 8000: stop it, or run with `--port 8001` |
| `ModuleNotFoundError: No module named 'agents'` or `'tools'` | Run the commands from the `orchestrator` folder (the `cd /d` line above) |

## Files

| File | Purpose |
|---|---|
| `main.py` | Terminal chat loop, LaTeX clean-up (`clean_answer`), friendly errors |
| `web.py` | FastAPI browser chat: chat, reset and info endpoints |
| `templates/index.html` | Chat page (chat bubbles, Markdown answers, light/dark theme) |
| `agents/orchestra_agent.py` | Parent agent with the two child-agent tools |
| `agents/calculator_agent.py` | Calculator child agent |
| `agents/currency_convertor_agent.py` | Currency Converter child agent |
| `tools/calculator_agent_tool.py` | Wraps the Calculator Agent as a tool for the parent |
| `tools/currency_convertor_agent_tool.py` | Wraps the Currency Converter Agent as a tool for the parent |
| `tools/calculator_tool.py` | `calculate`, `evaluate_expression`, `calculate_average` and the safe expression evaluator |
| `tools/currency_convertor_tool.py` | `convert_currency` (Frankfurter API) |
| `prompts.py` | System prompts for the parent and both children |
| `config.py` | Provider presets, model, rate limiting, retries |
| `requirements.txt` | Dependencies |
| `.vscode/settings.json` | Editor setting so VS Code finds the `agents` package |

`.env` is listed in `.gitignore`. Never commit it.
