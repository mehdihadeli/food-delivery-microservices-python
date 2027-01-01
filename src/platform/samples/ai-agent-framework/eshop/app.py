from fastapi import FastAPI

import platform_ai_agent_framework as framework
from eshop.agents import build_agents, build_reviewer
from eshop.routes.products import create_products_router
from eshop.routes.support import create_support_router
from platform_ai import (
    A2uiSupport,
    AgentOrchestrationType,
    AgentRegistry,
    AIOptions,
    build_agent_card,
    create_agent_discovery_router,
)


def create_app(options: AIOptions, *, port: int) -> FastAPI:
    assistant, triage = build_agents(options)
    reviewer = build_reviewer(options)
    team = framework.orchestration_as_agent(
        AgentOrchestrationType.SEQUENTIAL, [assistant, reviewer], name="support_team"
    )

    registry = AgentRegistry()
    framework.register_agent(registry, assistant)
    framework.register_agent(registry, triage)
    app = FastAPI(title="Food e-shop with Microsoft Agent Framework")
    app.include_router(create_agent_discovery_router(registry, path="/agents"))
    framework.map_agent_agui(app, agent=triage, path="/agui", a2ui=A2uiSupport())
    card = build_agent_card(
        name="eshop_triage",
        description="Helps resolve food e-shop issues.",
        url=f"http://127.0.0.1:{port}/a2a",
    )
    framework.map_agent_a2a(app, agent=triage, agent_path="/a2a", card=card)
    app.include_router(create_products_router())
    app.include_router(create_support_router(assistant=assistant, team=team, triage=triage))
    return app
