import re

from langchain.agents import create_agent
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.prompt import Prompt
from rich.text import Text
from config import describe

from agents.orchestra_agent import create_orchestra_agent


console = Console()
MAX_HISTORY = 20  # messages kept between turns, so follow-ups like "now double it" refer to the last answer

# LaTeX that models sometimes emit, mapped to plain symbols a terminal can show.
LATEX_SYMBOLS = {
    r"\times": "×", r"\div": "÷", r"\cdot": "·", r"\pm": "±", r"\approx": "≈", r"\neq": "≠",
    r"\leq": "≤", r"\geq": "≥", r"\sqrt": "√", r"\%": "%", r"\,": " ", r"\;": " ", r"\quad": "  ",
}


def clean_answer(text: str) -> str:
    """Turn LaTeX-style maths into plain text so the terminal shows 7 ÷ 0, not \\(7 \\div 0\\)."""
    text = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1) / (\2)", text)
    text = re.sub(r"\\text\{([^{}]*)\}", r"\1", text)
    for latex, symbol in LATEX_SYMBOLS.items():
        text = text.replace(latex, symbol)
    text = re.sub(r"\\[()\[\]]", "", text)        # \( \) \[ \] maths delimiters
    text = re.sub(r"\$\$?([^$\n]+?)\$\$?", r"\1", text)  # $...$ and $$...$$
    return text.replace("{", "").replace("}", "").strip()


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

    agent = create_orchestra_agent()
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
            continue

        try:
            with console.status("[cyan]Loading...[/]", spinner="dots"):

                response = agent.invoke({
                        "messages": [{"role": "user", "content": question}]
                    })
                
                answer = response["messages"][-1].content

            console.print(Panel(Markdown(clean_answer(answer)), title="[bold cyan]Orchestra Agent[/]",
                                title_align="left", border_style="cyan", padding=(0, 1)))

        except Exception as e:
            console.print(Panel(friendly_error(e), title="[bold red]Error[/]", title_align="left",
                                border_style="red", padding=(0, 1)))


if __name__ == "__main__":
    main()
