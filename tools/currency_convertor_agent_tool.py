from functools import lru_cache

from langchain.tools import tool

from tools.child_agent import ask_child

from agents.currency_convertor_agent import create_currency_covertor_agent


@lru_cache(maxsize=1)
def currency_convertor_agent():
    """Build the child agent once and reuse it (it keeps no state between calls)."""
    return create_currency_covertor_agent()


@tool
def currency_convertor_agent_tool(query: str) -> str:
    """Use this tool for currency conversion at today's exchange rate, e.g. "Convert 100 USD to INR"."""
    return ask_child(currency_convertor_agent(), query)
