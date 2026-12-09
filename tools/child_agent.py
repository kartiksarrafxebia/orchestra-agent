def ask_child(agent, query: str) -> str:
    """Run a child agent on one query and return its answer.

    Free models sometimes send a malformed tool call (a garbled tool name or a missing argument),
    which the provider rejects with "tool call validation failed". Retry up to 3 times; if it keeps
    failing, return an error text so the orchestra agent can tell the user, instead of the whole
    question crashing. Other errors (rate limits, bad API key) are raised as they are."""
    attempts = 3
    for attempt in range(1, attempts + 1):
        try:
            response = agent.invoke({"messages": [{"role": "user", "content": query}]})
            return response["messages"][-1].content
        except Exception as e:
            if "tool call validation failed" not in str(e):
                raise
            if attempt == attempts:
                return "Error: the agent could not complete this request. Please ask again."
