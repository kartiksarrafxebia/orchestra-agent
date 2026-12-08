from langchain.agents import create_agent
from tools.currency_convertor_tool import convert_currency
from config import get_llm
from prompts import SYSTEM_PROMPT_FOR_CURRENCY_CONVERTOR_AGENT

def create_currency_covertor_agent():

    llm = get_llm()

    tools = [
        convert_currency
    ]

    agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT_FOR_CURRENCY_CONVERTOR_AGENT
    )

    return agent
