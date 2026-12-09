from functools import lru_cache

from langchain.tools import tool

from tools.child_agent import ask_child

from agents.calculator_agent import create_calculator_agent


@lru_cache(maxsize=1)
def calculator_agent():
    """Build the child agent once and reuse it (it keeps no state between calls)."""
    return create_calculator_agent()


@tool
def calculator_agent_tool(query: str) -> str:
    """Use this tool for mathematical calculations. Send the complete calculation in one query,
    e.g. "15% of 240" or "(12 + 8) * 3"."""
    return ask_child(calculator_agent(), query)
