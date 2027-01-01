"""Dishka provider for the LangChain integration."""

from dishka import Provider, Scope, provide
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from platform_ai import AIOptions, Embedder, TextGenerator
from platform_ai_langgraph.adapters import LangChainEmbedder, LangChainTextGenerator
from platform_ai_langgraph.models import create_chat_model, create_embeddings


class LangChainProvider(Provider):
    """Registers the chat model, embeddings and the neutral ``Embedder`` / ``TextGenerator``.

    Requires ``AIOptions`` in the container, which ``platform_ai.AIProvider`` supplies.
    """

    @provide(scope=Scope.APP)
    def chat_model(self, options: AIOptions) -> BaseChatModel:
        return create_chat_model(options)

    @provide(scope=Scope.APP)
    def langchain_embeddings(self, options: AIOptions) -> Embeddings:
        return create_embeddings(options)

    @provide(scope=Scope.APP)
    def embedder(self, embeddings: Embeddings) -> Embedder:
        return LangChainEmbedder(embeddings)

    @provide(scope=Scope.APP)
    def text_generator(self, model: BaseChatModel) -> TextGenerator:
        return LangChainTextGenerator(model)
