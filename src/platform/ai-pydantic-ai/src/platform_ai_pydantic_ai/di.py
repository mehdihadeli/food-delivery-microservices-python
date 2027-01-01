"""Dishka provider for the Pydantic AI integration."""

from dishka import Provider, Scope, provide
from pydantic_ai import Agent
from pydantic_ai.embeddings import Embedder as PydanticEmbedder
from pydantic_ai.models import Model

from platform_ai import AIOptions, Embedder, TextGenerator
from platform_ai_pydantic_ai.adapters import PydanticAIEmbedder, PydanticAITextGenerator
from platform_ai_pydantic_ai.models import (
    create_chat_model,
    create_embedder,
    create_model_settings,
)


class PydanticAIProvider(Provider):
    """Registers the chat model, embedder and the neutral ``Embedder`` / ``TextGenerator``.

    Requires ``AIOptions`` in the container, which ``platform_ai.AIProvider`` supplies. Models are
    built lazily, so a missing embedding configuration only fails when embeddings are requested.
    """

    @provide(scope=Scope.APP)
    def chat_model(self, options: AIOptions) -> Model:
        return create_chat_model(options)

    @provide(scope=Scope.APP)
    def pydantic_embedder(self, options: AIOptions) -> PydanticEmbedder:
        return create_embedder(options)

    @provide(scope=Scope.APP)
    def embedder(self, embedder: PydanticEmbedder) -> Embedder:
        return PydanticAIEmbedder(embedder)

    @provide(scope=Scope.APP)
    def text_generator(self, model: Model, options: AIOptions) -> TextGenerator:
        agent: Agent[None, str] = Agent(model, model_settings=create_model_settings(options))
        return PydanticAITextGenerator(agent)
