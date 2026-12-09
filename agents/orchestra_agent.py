from langchain.agents import create_agent
from tools.currency_convertor_agent_tool import currency_convertor_agent_tool
from tools.calculator_agent_tool import calculator_agent_tool
from config import get_shared_llm
from prompts import SYSTEM_PROMPT

def create_orchestra_agent():

    llm = get_shared_llm()  # shared model and rate limiter

    tools = [
        calculator_agent_tool,
        currency_convertor_agent_tool
    ]

    agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT
    )

    return agent
