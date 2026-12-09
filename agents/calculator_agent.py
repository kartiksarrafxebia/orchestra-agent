from langchain.agents import create_agent

from tools.calculator_tool import calculate, calculate_average, evaluate_expression
from config import get_shared_llm
from prompts import SYSTEM_PROMPT_FOR_CALCULATOR_AGENT

def create_calculator_agent():

    llm = get_shared_llm()  # shared model and rate limiter

    tools = [
        calculate,
        evaluate_expression,
        calculate_average
    ]

    agent = create_agent(
        model=llm,
        tools=tools,
        system_prompt=SYSTEM_PROMPT_FOR_CALCULATOR_AGENT
    )

    return agent
