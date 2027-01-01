"""Dishka provider for the Agent Framework integration."""

from typing import Any

from agent_framework import ChatOptions, SupportsChatGetResponse
from dishka import Provider, Scope, provide

from platform_ai import AIOptions, Embedder, TextGenerator
from platform_ai_agent_framework.adapters import AgentFrameworkEmbedder, AgentFrameworkTextGenerator
from platform_ai_agent_framework.models import (
    create_chat_client,
    create_chat_options,
    create_embedding_client,
)


class AgentFrameworkProvider(Provider):
    """Registers the chat client and the neutral ``Embedder`` / ``TextGenerator``.

    Requires ``AIOptions`` in the container, which ``platform_ai.AIProvider`` supplies. Clients
    are built lazily, so a missing embedding configuration only fails when embeddings are used.
    """

    @provide(scope=Scope.APP)
    def chat_client(self, options: AIOptions) -> SupportsChatGetResponse[Any]:
        return create_chat_client(options)

    @provide(scope=Scope.APP)
    def embedder(self, options: AIOptions) -> Embedder:
        return AgentFrameworkEmbedder(create_embedding_client(options))

    @provide(scope=Scope.APP)
    def text_generator(
        self, client: SupportsChatGetResponse[Any], options: AIOptions
    ) -> TextGenerator:
        chat_options: ChatOptions[Any] = create_chat_options(options)
        return AgentFrameworkTextGenerator(client, options=chat_options)
