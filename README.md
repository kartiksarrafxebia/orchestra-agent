# Orchestra AI Agent

A **multi-agent** LangChain app. One parent agent (the "orchestra") reads your question and hands it to the right specialist child agent:

- the **Calculator Agent** for arithmetic, such as *"15% of 240"* or *"(12 + 8) * 3"*;
- the **Currency Converter Agent** for conversions at **today's** exchange rate, such as *"Convert 100 USD to INR"*.

It can also combine both, as in *"Convert 100 USD to INR and calculate 18% of the converted amount"*, and it remembers the conversation, so follow-ups like *"now double it"* work. The models decide **what** to do. Python tools do the arithmetic and fetch real exchange rates, so numbers are never guessed. Anything else gets the reply **"I can't help with that."** You can chat with it in the **browser** (FastAPI) or in the **terminal**.

## How it works

```
Your question (+ earlier questions and answers in this chat)
     │
     ▼
Orchestra agent (parent)                      agents/orchestra_agent.py
     │  works out the intent and picks a child agent
     │  (both, one after the other, if the task needs both)
     │  out of scope → "I can't help with that." (no child agent called)
     │
     ├──► calculator_agent_tool ──► Calculator Agent (child)
     │                                 │  evaluate_expression / calculate_average / calculate
     │                                 ▼
     │                              exact result (plain Python, size-limited)
     │
     └──► currency_convertor_agent_tool ──► Currency Converter Agent (child)
                                       │  convert_currency (today's rate only)
                                       ▼
                                    Frankfurter API (free, no key)
     │
     ▼
Parent writes the answer ──► browser chat or terminal
```

Each child agent is wrapped as a LangChain **tool** (`tools/*_agent_tool.py`). To the parent, a child agent is just another tool it can call with a plain-language `query`. The child runs its own agent loop with its own tools and system prompt, and returns its answer as text.

| Part | Technology |
|---|---|
| Agents | LangChain 1.x `create_agent` (LangGraph underneath): 1 parent + 2 children |
| LLM | Groq (default), OpenRouter, Hugging Face or Ollama, all OpenAI-compatible (`config.py`). All three agents share **one** model client and rate limiter (`get_shared_llm`) |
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
- route arithmetic to the Calculator Agent, and conversions to the Currency Converter Agent;
- call each child at most once per task, with the complete request;
- use the earlier conversation to complete follow-ups (after "36", "now double it" becomes "36 * 2");
- for a request that needs both, run them in order (convert first, then calculate on the converted amount) and combine the answers;
- never calculate or invent exchange rates itself;
- reply exactly **"I can't help with that."** to anything out of scope, without calling a child agent. That covers poems and other off-topic requests, algebra such as "Solve x + 2 = 5", cryptocurrencies such as "100 BTC to USD", and historical rates. For historical rates it adds "I can only convert at today's exchange rate."

### Calculator Agent (child)

`agents/calculator_agent.py`, tools in `tools/calculator_tool.py`, prompt `SYSTEM_PROMPT_FOR_CALCULATOR_AGENT`.

| Tool | Does |
|---|---|
| `evaluate_expression` | The main tool: a whole expression with brackets and BODMAS, e.g. `(12 + 8) * 3 - 4 / 2` or `240 * 15 / 100`. Accepts `×`, `÷` and `^`. Parses the arithmetic safely and **never runs code** (no `eval()`). Its result goes straight back to the parent |
| `calculate_average` | Average of 1 to 100 numbers. Its result goes straight back to the parent |
| `calculate` | One operation (used for square roots) |

Limits, so one input can't freeze the server:
- up to 500 characters and 100 numbers and operators per expression;
- powers up to 10,000;
- results up to about 3,900 digits (`MAX_RESULT_BITS`). A power is checked **before** it is computed, so `((10**1000)**1000)**100` is refused immediately.

Big whole numbers are shown in scientific form with their size: `10**400` gives `1e+400 (401 digits)`. Division by zero, square roots of negative numbers and results that are too large come back as clear errors. Results have no floating-point noise (`0.1 + 0.2` gives `0.3`). Letters, as in `x + 2`, are rejected, and the agent replies "I can't help with that." to algebra.

### Currency Converter Agent (child)

`agents/currency_convertor_agent.py`, tool in `tools/currency_convertor_tool.py`, prompt `SYSTEM_PROMPT_FOR_CURRENCY_CONVERTOR_AGENT`.

`convert_currency(amount, from_currency, to_currency)` uses **today's (latest) rate only**: there is no date argument.
- `amount` must be greater than zero. Uses `Decimal` and rounds the result to 2 decimal places.
- Three-letter ISO codes (`USD`, `INR`, `EUR`, ...), lower case accepted. Anything else gets "… is not a valid currency code".
- Common cryptocurrencies (BTC, ETH, USDT, …) are refused in code with "I can't help with that."
- An unknown code such as `ABC` gives "No exchange rate is available for ABC to USD. One of these currency codes is not supported." The API's address and raw error text are never shown.
- Network problems and unexpected API replies get their own messages, not a date or amount error.
- Returns the original amount, converted amount, exchange rate, rate date and source. Its result goes straight back to the parent.

These are **reference rates**: banks and transfer services add their own margin.

## Setup (once, in cmd)

```cmd
cd /d C:\Users\KartikSarraf\python-projects\orchestrator
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -r requirements.txt
copy .env.example .env
notepad .env
```

In `.env`, set `GROQ_API_KEY` (free key from console.groq.com) and optionally `MODEL` (see [Models and limits](#models-and-limits)).

Without a key the browser page still opens, and your first question gets a message explaining what to add. The terminal app shows the same message and exits.

Use Python 3.11–3.13. Python 3.15 on this laptop has a broken pip, so don't create the venv with it.

## Run

### Browser chat (FastAPI)

```cmd
cd /d C:\Users\KartikSarraf\python-projects\orchestrator
.venv\Scripts\python.exe -m uvicorn web:app --port 8000
```

Then open http://127.0.0.1:8000.
- Each browser tab is its own conversation. Click **New chat** to start over.
- Messages can be up to 500 characters. Longer text stays in the box with a message, so you can shorten it. Clicking **Send** on an empty box asks you to type a question.
- Press Ctrl+C in cmd to stop the server.
- If port 8000 is already in use by another agent, use `--port 8001`.

| Endpoint | Purpose |
|---|---|
| `GET /` | Chat page (`templates/index.html`) |
| `POST /api/chat` | `{session_id, message}` → `{answer}` (or `{error}`). Invalid input returns 422 with a one-sentence `detail` |
| `POST /api/reset` | `{session_id}` → forgets that chat |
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
| `15% of 240`, then `now double it` | Calculator Agent (twice) |
| `(12 + 8) * 3 - 4 / 2` | Calculator Agent |
| `average of 4, 8, 15, 16, 23, 42` | Calculator Agent |
| `Convert 100 USD to INR`, then `and in euros?` | Currency Converter Agent (twice) |
| `Convert 100 USD to INR and calculate 18% of the converted amount` | Currency Converter Agent, then Calculator Agent |
| `50 EUR to GBP on 2025-01-15` | None: "I can't help with that. I can only convert at today's exchange rate." |
| `100 BTC to USD`, `Solve x + 2 = 5`, `Write me a poem` | None: "I can't help with that." |

## Model calls per question

Every agent step is a request to the model, so each question costs several:

| Question type | Model calls |
|---|---|
| Out of scope (refused) | 1 |
| One task (maths or one conversion) | about 3: parent → child → parent writes the answer |
| Combined task (convert, then calculate) | about 5 |

To keep this low:
- the child agents' tools send their result **straight back** (`return_direct`), so a child makes one model call instead of two;
- each child is called once with the complete request;
- the history keeps only your questions and the final answers (no tool traffic), so requests stay small;
- the parent prompt is short (about 600 tokens), because Groq's free tier counts every token sent;
- one shared rate limiter paces all three agents together (25 requests per minute by default on Groq), and the same child agent is never called twice at once;
- the child agents are built once and reused.

**No made-up numbers.** If the parent answers with new numbers without calling a child agent (for example it reuses a rate from earlier in the chat), the app asks it once more. If it still doesn't call one, you get "I couldn't get a verified result for that" instead of an unchecked number. Broken tool calls from the model are retried up to 3 times. Both of these occasionally add a call or two.

Typical times on the Groq free tier: refusals and simple questions take about 10 seconds, conversions about 20, and combined or follow-up conversions up to about a minute when the per-minute token limit is reached.

## Limitations

- **Today's rate only.** No historical rates, by design.
- **Arithmetic only.** No algebra, calculus or statistics beyond an average.
- **Conversation memory lasts only while the app runs.** History is kept per browser tab (last 20 messages) and is lost when the server restarts or you click **New chat**.
- **Scope rules are mostly in the prompt.** Crypto codes and algebra (letters in an expression) are also blocked in code, but a free model can still occasionally misjudge an off-topic request.

## Models and limits

Default: Groq `qwen/qwen3.8-27b`. Also good: `openai/gpt-oss-20b`, `openai/gpt-oss-120b`. Set `MODEL=` in `.env`, or run `set MODEL=openai/gpt-oss-20b` in cmd for one session. The parent and both children use the same model.

Groq's free tier limits each model to **8,000 tokens per minute** and **1,000 requests per day**, plus a daily token cap, all shared with everything else that uses the same key (your other agents too). At 3–5 requests per question that's roughly 200–300 questions a day. When the per-minute limit is reached, the app waits and retries automatically, which is why some answers take longer. If you see "Today's free token limit for this model is used up", switch model or wait.

The Frankfurter API needs internet access but no key.

## Settings (`.env`)

| Setting | Default | Purpose |
|---|---|---|
| `PROVIDER` | groq | `groq`, `openrouter`, `huggingface` or `ollama` |
| `MODEL` | provider default | Model id (used by all three agents) |
| `GROQ_API_KEY` / `OPENROUTER_API_KEY` / `HF_TOKEN` | | Key for your provider |
| `REQUESTS_PER_MINUTE` | 25 on Groq | Request pacing, shared by all three agents |
| `MAX_OUTPUT_TOKENS` | 900 (Qwen on Groq), 3000 (gpt-oss) | Answer length cap |
| `REASONING_EFFORT` | medium (gpt-oss) | `low` is faster |
| `BASE_URL` | | Point at any other OpenAI-compatible server |

For Ollama, also run `uv pip install --python .venv\Scripts\python.exe langchain-ollama`.

## Troubleshooting

| Message | What to do |
|---|---|
| `GROQ_API_KEY is not set. Create a .env file ...` | Run `copy .env.example .env`, add your key, and restart |
| `Today's free token limit for this model is used up` | Switch model (`MODEL=openai/gpt-oss-20b`) or wait until the limit resets |
| `Too many requests this minute` | Wait a few seconds and ask again |
| `The API key was rejected` | Check `GROQ_API_KEY` in `.env` |
| `tool call validation failed` | The free model sent a malformed tool call twice in a row (it retries once). Ask again, or switch model |
| `No exchange rate is available for ...` | One of the currency codes isn't supported. Check it (for example `INR`, not `RS`) |
| `The exchange-rate service could not be reached` / `did not respond in time` | No internet access to `api.frankfurter.dev`. Check your connection or proxy |
| `The result is too large to calculate` | The answer would have more than about 3,900 digits |
| `I couldn't get a verified result for that` | The model tried to answer without the child agent twice. Ask again with the full details, e.g. "Convert 100 USD to EUR" |
| Answers take 30–60 seconds | The per-minute token limit was reached, and the app is waiting to retry. Wait a little between questions, and stop other agents that use the same Groq key |
| Browser page doesn't load | Check that the uvicorn command is still running and that you opened the same port |
| `[Errno 10048] ... address already in use` | Another app uses port 8000: stop it, or run with `--port 8001` |
| `ModuleNotFoundError: No module named 'agents'` or `'tools'` | Run the commands from the `orchestrator` folder (the `cd /d` line above) |

## Files

| File | Purpose |
|---|---|
| `main.py` | Terminal chat loop, `ask_orchestra` (conversation history, retries, no-made-up-numbers check), LaTeX clean-up, friendly errors |
| `web.py` | FastAPI browser chat: chat, reset and info endpoints; one history per browser tab; readable 422 errors |
| `templates/index.html` | Chat page (chat bubbles, Markdown answers, input checks, light/dark theme) |
| `agents/orchestra_agent.py` | Parent agent with the two child-agent tools |
| `agents/calculator_agent.py` | Calculator child agent |
| `agents/currency_convertor_agent.py` | Currency Converter child agent |
| `tools/calculator_agent_tool.py` | Wraps the Calculator Agent as a tool for the parent (built once, reused) |
| `tools/currency_convertor_agent_tool.py` | Wraps the Currency Converter Agent as a tool for the parent (built once, reused) |
| `tools/calculator_tool.py` | `evaluate_expression`, `calculate_average`, `calculate` and the size-limited safe evaluator |
| `tools/currency_convertor_tool.py` | `convert_currency` (Frankfurter API, today's rate) |
| `tools/child_agent.py` | Runs a child agent, retrying broken tool calls |
| `prompts.py` | System prompts for the parent and both children |
| `config.py` | Provider presets, model, shared model client (`get_shared_llm`), rate limiting, retries |
| `requirements.txt` | Dependencies |
| `.env.example` | Template for `.env` (keys stay out of git) |
| `.vscode/settings.json` | Editor setting so VS Code finds the `agents` package |

`.env` is listed in `.gitignore`. Never commit it.
