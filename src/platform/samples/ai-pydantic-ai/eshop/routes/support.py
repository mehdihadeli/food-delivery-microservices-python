from fastapi import APIRouter
from pydantic_ai import Agent

from eshop.agents import ask
from eshop.models.chat_reply import ChatReply
from eshop.models.chat_request import ChatRequest


def create_support_router(
    *, assistant: Agent[None, str], team: Agent[None, str], triage: Agent[None, str]
) -> APIRouter:
    router = APIRouter(prefix="/support")

    @router.post("/chat")
    async def chat(body: ChatRequest) -> ChatReply:
        return ChatReply(reply=await ask(assistant, body.message))

    @router.post("/review")
    async def review(body: ChatRequest) -> ChatReply:
        return ChatReply(reply=await ask(team, body.message))

    @router.post("/triage")
    async def triage_endpoint(body: ChatRequest) -> ChatReply:
        return ChatReply(reply=await ask(triage, body.message))

    return router
