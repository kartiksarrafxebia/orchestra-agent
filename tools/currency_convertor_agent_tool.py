from langchain.tools import tool

from agents.currency_convertor_agent import create_currency_covertor_agent

@tool
def currency_convertor_agent_tool(query: str) -> str:
    """Use this tool for current conversion."""
    agent = create_currency_covertor_agent()
    response = agent.invoke({
        "messages": [{"role": "user", "content": query}]
    })

    return response["messages"][-1].content