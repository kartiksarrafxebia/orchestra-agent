from langchain.tools import tool

from agents.calculator_agent import create_calculator_agent

@tool
def calculator_agent_tool(query: str) -> str:
    """Use this tool for mathematical calculations."""
    agent = create_calculator_agent()
    response = agent.invoke({
        "messages": [{"role": "user", "content": query}]
    })

    return response["messages"][-1].content