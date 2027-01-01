from fastapi import FastAPI

from eshop.agents import run_support, support_stream
from eshop.routes.products import create_products_router
from eshop.routes.support import create_support_router
from platform_ai import (
    AgentRegistry,
    build_agent_card,
    create_agent_discovery_router,
    map_a2a_agent,
    map_agui_agent,
)


def create_app(port: int) -> FastAPI:
    registry = AgentRegistry()
    registry.register(name="support", agent=support_stream, description="E-shop support")
    app = FastAPI(title="Food e-shop (platform-ai)")
    app.include_router(create_agent_discovery_router(registry, path="/agents"))
    map_agui_agent(app, path="/agui", streamer=support_stream)
    card = build_agent_card(
        name="eshop_support",
        description="Helps customers with food e-shop orders.",
        url=f"http://127.0.0.1:{port}/a2a",
    )
    map_a2a_agent(app, agent_path="/a2a", card=card, run=run_support)
    app.include_router(create_products_router())
    app.include_router(create_support_router())
    return app
