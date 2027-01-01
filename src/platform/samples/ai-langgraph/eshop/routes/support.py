from fastapi import APIRouter

import platform_ai_langgraph as framework
from eshop.agents import ask
from eshop.models.chat_reply import ChatReply
from eshop.models.chat_request import ChatRequest


def create_support_router(
    *, assistant: framework.Agent, team: framework.Agent, triage: framework.Agent
) -> APIRouter:
    router = APIRouter()

    @router.post("/support/chat")
    async def chat(body: ChatRequest) -> ChatReply:
        return ChatReply(reply=await ask(assistant, body.message))

    @router.post("/support/review")
    async def review(body: ChatRequest) -> ChatReply:
        return ChatReply(reply=await ask(team, body.message))

    @router.post("/support/triage")
    async def triage_endpoint(body: ChatRequest) -> ChatReply:
        return ChatReply(reply=await ask(triage, body.message))

    return router
