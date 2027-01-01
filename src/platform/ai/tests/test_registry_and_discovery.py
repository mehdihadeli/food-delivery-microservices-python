import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from platform_ai import AgentOrchestrationType, AgentRegistry, create_agent_discovery_router
from platform_ai.orchestration import UnsupportedOrchestrationError


def should_register_and_resolve_agent_when_name_is_unique() -> None:
    registry = AgentRegistry()
    agent = object()

    registry.register(name="catalog", agent=agent, description="Answers catalog questions")

    item = registry.get("catalog")
    assert item.agent is agent
    assert item.description == "Answers catalog questions"
    assert "catalog" in registry
    assert len(registry) == 1


def should_reject_duplicate_names_when_registering() -> None:
    registry = AgentRegistry()
    registry.register(name="a", agent=object())

    with pytest.raises(ValueError, match="already registered"):
        registry.register(name="a", agent=object())


def should_reject_blank_names_when_registering() -> None:
    with pytest.raises(ValueError, match="blank"):
        AgentRegistry().register(name="  ", agent=object())


def should_raise_key_error_when_agent_is_unknown() -> None:
    with pytest.raises(KeyError, match="missing"):
        AgentRegistry().get("missing")


def should_list_agents_without_null_descriptions_when_discovering() -> None:
    registry = AgentRegistry()
    registry.register(name="catalog", agent=object(), description="Catalog expert")
    registry.register(name="basket", agent=object())
    app = FastAPI()
    app.include_router(create_agent_discovery_router(registry, path="/agents"))

    response = TestClient(app).get("/agents")

    assert response.status_code == 200
    assert response.json() == [
        {"name": "catalog", "description": "Catalog expert"},
        {"name": "basket"},
    ]


def should_see_late_registrations_when_discovering() -> None:
    registry = AgentRegistry()
    app = FastAPI()
    app.include_router(create_agent_discovery_router(registry, path="/agents"))
    client = TestClient(app)

    assert client.get("/agents").json() == []
    registry.register(name="late", agent=object())

    assert client.get("/agents").json() == [{"name": "late"}]


def should_mention_framework_and_type_when_orchestration_is_unsupported() -> None:
    error = UnsupportedOrchestrationError(
        framework="LangGraph",
        orchestration=AgentOrchestrationType.MAGENTIC,
    )

    assert "LangGraph" in str(error)
    assert "magentic" in str(error)
    assert isinstance(error, NotImplementedError)


def should_expose_all_orchestration_types_when_listing() -> None:
    assert [t.value for t in AgentOrchestrationType] == [
        "normal",
        "sequential",
        "concurrent",
        "handoff",
        "group_chat",
        "magentic",
    ]
