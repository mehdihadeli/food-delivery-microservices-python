from fastapi import APIRouter

from eshop.agents import run_support
from eshop.models.chat_reply import ChatReply
from eshop.models.chat_request import ChatRequest


def create_support_router() -> APIRouter:
    router = APIRouter(prefix="/support")

    @router.post("/chat")
    async def chat(body: ChatRequest) -> ChatReply:
        return ChatReply(reply=await run_support(body.message))

    return router
