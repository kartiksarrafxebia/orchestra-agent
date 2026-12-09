import re

from langchain_core.messages import AIMessage, HumanMessage
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.text import Text
from config import describe

from agents.orchestra_agent import create_orchestra_agent


console = Console()
MAX_HISTORY = 20  # messages kept between turns, so follow-ups like "now double it" refer to the last answer
MAX_MESSAGE_LENGTH = 500  # same limit as the chat box in templates/index.html

# LaTeX that models sometimes emit, mapped to plain symbols a terminal can show.
LATEX_SYMBOLS = {
    r"\times": "×", r"\div": "÷", r"\cdot": "·", r"\pm": "±", r"\approx": "≈", r"\neq": "≠",
    r"\leq": "≤", r"\geq": "≥", r"\sqrt": "√", r"\%": "%", r"\,": " ", r"\;": " ", r"\quad": "  ",
}


def clean_answer(text: str) -> str:
    """Turn LaTeX-style maths into plain text so the terminal shows 7 ÷ 0, not \\(7 \\div 0\\)."""
    text = re.sub(r"(?s)^.*</think>", "", text)   # reasoning models sometimes leak their thinking
    text = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1) / (\2)", text)
    text = re.sub(r"\\text\{([^{}]*)\}", r"\1", text)
    for latex, symbol in LATEX_SYMBOLS.items():
        text = text.replace(latex, symbol)
    text = re.sub(r"\\[()\[\]]", "", text)        # \( \) \[ \] maths delimiters
    # No $...$ rule: currency answers contain amounts like "$100 is about $120", which it would strip.
    return text.replace("{", "").replace("}", "").strip()


def ask_orchestra(agent, history, question):
    """Send the question with the conversation so far; returns (answer, updated history).

    Only your questions and the agent's final answers are kept, not the tool calls in between:
    that is enough for follow-ups like "now double it", keeps each request small (fewer tokens),
    and never leaves a tool result without the call that produced it when old messages are dropped."""
    answer = _invoke(agent, history, question)
    if _unverified(answer, question):
        # The parent gave numbers without asking a child agent (e.g. reused or guessed a rate from
        # earlier in the chat). Ask once more, reminding it; never pass on an unverified number.
        answer = _invoke(agent, history, question + VERIFY_REMINDER)
        if _unverified(answer, question):
            answer = _Turn(UNVERIFIED_REPLY)
    kept = history + [HumanMessage(question), AIMessage(clean_answer(str(answer)))]
    return answer, kept[-MAX_HISTORY:]


VERIFY_REMINDER = ("\n\n(Note from the app: call the right child agent for this message. "
                   "Do not answer from earlier messages or from memory.)")
UNVERIFIED_REPLY = ("I couldn't get a verified result for that. "
                    "Please ask again with the full details, for example \"Convert 100 USD to EUR\".")


class _Turn(str):
    """The final answer text, remembering whether a child agent was called to produce it."""
    used_child_agent = False


def _invoke(agent, history, question) -> _Turn:
    attempts = 3
    for attempt in range(1, attempts + 1):
        try:
            response = agent.invoke({"messages": history + [HumanMessage(question)]})
            break
        except Exception as e:
            # Free models sometimes send a malformed tool call (e.g. a garbled tool name), which Groq
            # rejects outright: try again, up to 3 attempts in all.
            if attempt < attempts and "tool call validation failed" in str(e):
                continue
            raise
    new_messages = response["messages"][len(history) + 1:]
    turn = _Turn(new_messages[-1].content if new_messages else "")
    turn.used_child_agent = any(m.type == "tool" for m in new_messages)
    return turn


NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "") for n in NUMBER_RE.findall(text)}


def _unverified(answer: _Turn, question: str) -> bool:
    """True for an answer with NEW numbers (not already in the question) although no child agent
    was called for it. Refusals, and clarifying questions that only repeat your numbers, are fine."""
    text = clean_answer(str(answer))
    if answer.used_child_agent or text.startswith("I can't help with that"):
        return False
    return bool(_numbers(text) - _numbers(question))


def friendly_error(e: Exception) -> str:
    msg = str(e)
    if "tokens per day" in msg or "(TPD)" in msg:
        wait = re.search(r"try again in ([\dhms.]+)", msg)
        return ("Today's free token limit for this model is used up"
                + (f" (try again in {wait.group(1).split('.')[0]}s)" if wait else "")
                + ".\nSwitch model for this window:  set MODEL=openai/gpt-oss-20b")
    if "429" in msg or "rate limit" in msg.lower():
        return "Too many requests this minute. Wait a few seconds and ask again."
    if "401" in msg or "invalid api key" in msg.lower():
        return "The API key was rejected. Check GROQ_API_KEY in .env."
    return msg[:300]


def main():

    try:
        agent = create_orchestra_agent()
    except Exception as e:  # e.g. no API key yet: explain instead of showing a traceback
        console.print(Panel(friendly_error(e), title="[bold red]Cannot start[/]", title_align="left",
                            border_style="red", padding=(0, 1)))
        return
    history = []  # earlier questions and answers, so "now double it" works

    console.print(Panel(
        Text.assemble(("ORCHESTRA AI AGENT\n", "bold cyan"),
                      (f"Model: {describe()}\n", "dim"),
                      ("Try: 15% of 240  ·  (12 + 8) * 3  ·  average of 4, 8, 15\n", "dim"),
                      ("Try: Convert 100 USD to INR  ·  Convert 100 EUR to GBP\n", "dim"),
                      ("Type exit to quit", "dim")),
        border_style="cyan", expand=False, padding=(1, 4)))

    while True:

        try:
            question = Prompt.ask("\n[bold green]You[/]").strip().lstrip("\ufeff")  # PowerShell pipes may add a BOM
        except (EOFError, KeyboardInterrupt):  # Ctrl+C / Ctrl+Z or end of piped input
            console.print("\n[cyan]Goodbye![/]")
            break

        if question.lower() in ["exit", "quit"]:
            console.print("[cyan]Goodbye![/]")
            break

        if not question:
            console.print("[yellow]Please type a question first.[/]")
            continue

        if len(question) > MAX_MESSAGE_LENGTH:
            console.print(f"[yellow]Your message is too long ({len(question)} characters). "
                          f"The limit is {MAX_MESSAGE_LENGTH}.[/]")
            continue

        try:
            with console.status("[cyan]Thinking...[/]", spinner="dots"):
                answer, history = ask_orchestra(agent, history, question)

            console.print(Panel(Markdown(clean_answer(answer)), title="[bold cyan]Orchestra Agent[/]",
                                title_align="left", border_style="cyan", padding=(0, 1)))

        except Exception as e:
            console.print(Panel(friendly_error(e), title="[bold red]Error[/]", title_align="left",
                                border_style="red", padding=(0, 1)))


if __name__ == "__main__":
    main()
