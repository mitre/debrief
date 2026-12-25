from app.objects.c_agent import Agent


def agents_of(operations):
    """By paw: the agents in the lists of the operations, then those that are in none any more but got a step."""
    agents = {}
    for operation in operations:
        for agent in operation.agents or []:
            if agent:
                agents.setdefault(agent.paw, agent)
    for operation in operations:
        for link in operation.chain or []:
            if link.paw and link.paw not in agents:
                agents[link.paw] = _agent_of_step(operation, link)
    return agents


def _agent_of_step(operation, link):
    """The agent as the operation remembers it. An older saved operation remembers none, and one that belongs to the
    other team now is not shown: then only what the step tells is known."""
    agent = getattr(operation, 'agents_used', {}).get(link.paw)
    if agent and not agent.belongs_to_other_team(operation.access):
        return agent
    told = dict(host=link.host, platform=link.executor and link.executor.platform)
    # Caldera gives every new agent a group and a privilege. The step does not tell them, so they stay empty.
    agent = Agent(paw=link.paw, group=None, privilege='', **{name: value for name, value in told.items() if value})
    agent.created = agent.last_seen = link.decide  # the only time that the step tells of it
    return agent
