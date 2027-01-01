"""Registry of the agents hosted by an application, used for discovery and lookup."""

from collections.abc import Iterator
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RegisteredAgent:
    """An agent together with its public description."""

    name: str
    agent: object
    description: str | None = None


class AgentRegistry:
    """Keeps named agents of any framework so they can be listed and resolved."""

    def __init__(self) -> None:
        self._agents: dict[str, RegisteredAgent] = {}

    def register(self, *, name: str, agent: object, description: str | None = None) -> None:
        """Register an agent.

        Raises:
            ValueError: When the name is blank or already registered.
        """
        if not name.strip():
            message = "Agent name must not be blank."
            raise ValueError(message)
        if name in self._agents:
            message = f"Agent '{name}' is already registered."
            raise ValueError(message)
        self._agents[name] = RegisteredAgent(name=name, agent=agent, description=description)

    def get(self, name: str) -> RegisteredAgent:
        """Return the registered agent.

        Raises:
            KeyError: When no agent has that name.
        """
        try:
            return self._agents[name]
        except KeyError:
            message = f"No agent is registered with the name '{name}'."
            raise KeyError(message) from None

    def __contains__(self, name: object) -> bool:
        return name in self._agents

    def __iter__(self) -> Iterator[RegisteredAgent]:
        return iter(self._agents.values())

    def __len__(self) -> int:
        return len(self._agents)
