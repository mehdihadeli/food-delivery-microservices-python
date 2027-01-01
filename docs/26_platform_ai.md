# Platform AI packages

The .NET `BuildingBlocks.AI` and `BuildingBlocks.VectorDB` projects are ported as five packages in `src/platform/`. The .NET code is tied to `Microsoft.Extensions.AI` and Microsoft Agent Framework. Here the framework-neutral parts live in one core package, and each agent framework gets its own integration package that implements the same contracts.

```mermaid
flowchart TD
    ai[platform-ai<br/>options, protocols, registry, A2A, MCP,<br/>AG-UI, ACP, A2UI]
    vdb[platform-vectordb<br/>stores, hybrid search, ingestor]
    pai[platform-ai-pydantic-ai]
    lg[platform-ai-langgraph]
    af[platform-ai-agent-framework]
    ai --> vdb
    ai --> pai
    ai --> lg
    ai --> af
```

Framework packages never depend on each other. `platform-vectordb` depends only on `platform-ai` protocols (`Embedder`, `TextGenerator`), so it works with any framework package.

## Package map

| Package                       | .NET source                                       | What it provides                                                                                                                                                                          |
| ----------------------------- | ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `platform-ai`                 | `AI` options, registry, A2A, MCP                  | `AIOptions`, `ModelOptions`, `get_provider_chat_defaults`, `Embedder`, `TextGenerator`, `AgentRegistry`, A2A card helpers, MCP client/server, `AgentStreamer`, AG-UI, ACP, `A2uiSupport`. |
| `platform-vectordb`           | `VectorDB`                                        | `VectorStore` protocol, `QdrantVectorStore`, `InMemoryVectorStore`, `SemanticSearch`, `DataIngestor`, `VectorDBProvider`.                                                                 |
| `platform-ai-pydantic-ai`     | `AI` with the Pydantic AI framework               | `create_chat_model`, `create_embedder`, `build_agent`, `agent_as_tool`, `create_mcp_toolsets`, A2A, AG-UI and ACP hosting, workflow agents, orchestrations, `PydanticAIProvider`.         |
| `platform-ai-langgraph`       | `AI` with LangChain and LangGraph                 | `create_chat_model`, `create_embeddings`, `build_agent`, `create_mcp_tools`, A2A, AG-UI and ACP hosting, workflow agents, orchestrations, `LangChainProvider`.                            |
| `platform-ai-agent-framework` | `AI` with Microsoft Agent Framework (closest one) | `create_chat_client`, `build_agent`, `agent_as_tool`, `create_mcp_tools`, A2A, AG-UI and ACP hosting, workflow agents, orchestrations, `AgentFrameworkProvider`.                          |

## Configuration

`AIOptions` reads environment variables with the prefix `AI_` and `__` for nesting. Optional values default to `None`; keys are `SecretStr`.

```bash
AI_CHAT__PROVIDER=ollama           # ollama | azure | openai
AI_CHAT__MODEL=qwen3:0.6b
AI_CHAT__ENDPOINT=http://localhost:11434
AI_EMBEDDING__PROVIDER=ollama
AI_EMBEDDING__MODEL=all-minilm
AI_TEMPERATURE=0.8

# Azure OpenAI: the deployment name replaces the model, and api_version is required.
AI_CHAT__PROVIDER=azure
AI_CHAT__DEPLOYMENT_NAME=gpt-deployment
AI_CHAT__ENDPOINT=https://example.openai.azure.com
AI_CHAT__API_VERSION=2024-06-01
AI_CHAT__API_KEY=...               # keep in the environment or an ignored .env file
```

Other prefixes:

- `VECTOR_STORE_`: vector database type, URL, collection naming, vector size (`VectorStoreOptions`).
- `MCP_`: named MCP servers, for example `MCP_SERVERS__CATALOG__URL=http://catalog/mcp` (`McpSettings`).

`get_provider_chat_defaults` returns the shared chat defaults: temperature, `max_output_tokens=10000`, `tool_choice="auto"`, one tool call at a time. For Ollama it adds `think=False` and `num_predict`.

## Usage

Compose the core provider with one framework provider and, if needed, the vector store provider:

```python
from dishka import make_async_container

from platform_ai import AIOptions, AIProvider, Embedder, TextGenerator
from platform_ai_agent_framework import AgentFrameworkProvider

container = make_async_container(AIProvider(options=AIOptions()), AgentFrameworkProvider())
embedder = await container.get(Embedder)
generator = await container.get(TextGenerator)
```

Agents, tools, and orchestrations use the same function names in every framework package:

```python
from platform_ai_agent_framework import agent_as_tool, build_agent, run_sequential

writer = build_agent(options, name="writer", instructions="Draft the text.")
editor = build_agent(options, name="editor", instructions="Edit the draft.")
result = await run_sequential([writer, editor], "Describe the catalog service.")
print(result.output, [turn.agent for turn in result.turns])
```

`run_orchestration(AgentOrchestrationType.X, agents, task)` dispatches to the matching helper.

## Runnable Samples

Examples for the AI packages live in `src/platform/samples/`, one folder per sample. From the
workspace root, run `uv sync --all-packages --all-groups` first. The core and vector examples work offline:

```bash
uv run python src/platform/samples/ai/main.py
uv run python src/platform/samples/vectordb/main.py
uv run python src/platform/samples/vectordb/main.py --qdrant
```

The vector example demonstrates dense and hybrid search with either the in-memory store or an
in-memory Qdrant instance. Its small vocabulary-based embedder is not a production semantic model. The
three framework examples (`ai-pydantic-ai/`, `ai-langgraph/`, `ai-agent-framework/`) use DeepSeek's
[OpenAI-compatible endpoint](https://api-docs.deepseek.com/).
Set `DEEPSEEK_API_KEY` in your environment or the ignored root `.env`; `DEEPSEEK_MODEL` optionally
overrides `deepseek-flash`. Calls use the real API and may incur charges.

```bash
uv run python src/platform/samples/ai-pydantic-ai/main.py chat
uv run python src/platform/samples/ai-langgraph/main.py workflow
uv run python src/platform/samples/ai-agent-framework/main.py team
```

Each framework sample keeps `main.py` as a thin CLI entry point. Its logic lives in an `eshop/` package with
`config.py`, `prompts.py`, `catalog.py`, `agents.py`, `local.py`, `hosting.py`, `app.py`, `routes/`, and `models/`.
The `ai` and `vectordb` samples follow the same layout: `ai` uses `eshop/` with `catalog.py`, `prompts.py`,
`agents.py`, `app.py`, `hosting.py`, `routes/`, and `models/`; `vectordb` uses `eshop/` with `catalog.py`,
`embedding.py`, `explanation.py`, `ingestion.py`, `app.py`, `routes/`, and `models/`.

Each framework script accepts `chat`, `workflow`, `team`, `tool`, `serve`, `acp`, and `mcp`.
`serve` starts a loopback-only server on port 8008 (override with `--port`), with discovery at
`/agents`, A2A at `/a2a`, and AG-UI with A2UI at `/agui`. `acp` and `mcp` speak their respective
protocols over stdio; connect a compatible client. These examples have no authentication and are
for local use only. Model responses may be incorrect; review them before acting on them.

The examples opt in to `platform_core.environment.load_environment()` before reading settings.
It loads `.env` relative to the current working directory using
[python-dotenv](https://github.com/theskumar/python-dotenv), leaves existing environment variables
unchanged by default, and accepts an explicit path and `override=True`. It does not load files on
import; missing files are ignored.

## .NET to Python mapping

| .NET                                  | Python                                                                                                    |
| ------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| `IChatClient`, `IEmbeddingGenerator`  | Framework chat model or client; neutral `TextGenerator` and `Embedder` protocols.                         |
| `AgentOrchestrationType`              | `platform_ai.AgentOrchestrationType`; unsupported ones raise `UnsupportedOrchestrationError`.             |
| Agent as AI function                  | `agent_as_tool` (suffix `LocalAgentTool`).                                                                |
| A2A remote agent as AI function       | `remote_agent_as_tool` / `remote_card_as_tool` (suffix `RemoteAgentTool`).                                |
| MCP client tools                      | `create_mcp_tools` from an `McpClientRegistry`; framework-specific tool objects.                          |
| `MapA2A`                              | `map_agent_a2a(app, agent=, agent_path=, card=)` on a FastAPI app, built on `platform_ai.map_a2a_agent`.  |
| Workflow as agent                     | `workflow_as_agent`, `orchestration_as_agent` (AG-UI: `map_agent_agui`; ACP: `serve_agent_acp`).          |
| `DbContext` data source for ingestion | A loader callable passed to `DataIngestor`.                                                               |
| Hybrid search                         | Dense search plus keyword search merged with reciprocal rank fusion; the threshold applies to dense hits. |

## Workflows as agents, ACP, AG-UI and A2UI

Every framework package exposes the same functions, so a workflow is hosted the same way as an agent.

| Function                                               | Purpose                                                                                                       |
| ------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------- |
| `workflow_as_agent(run, name=)`                        | Wraps an async `str -> str` workflow as an agent. Agent Framework also accepts a `Workflow` object.           |
| `orchestration_as_agent(orchestration, agents, name=)` | Wraps any supported orchestration as one agent, so it can be a tool, a remote agent or a registry entry.      |
| `agent_streamer(agent)`                                | Turns an agent into a neutral `AgentStreamer` that yields `TextDelta`, `ToolCallStarted`, `ToolCallFinished`. |
| `map_agent_agui(app, agent=, path=, a2ui=None)`        | Serves the agent over [AG-UI](https://docs.ag-ui.com) (server-sent events) at `POST {path}`.                  |
| `serve_agent_acp(agent, name=None)`                    | Serves the agent over the [Agent Client Protocol](https://agentclientprotocol.com/) on stdio.                 |

A workflow agent works with `agent_as_tool`, `register_agent` and `map_agent_a2a` like any other agent:

```python
from fastapi import FastAPI

from platform_ai import A2uiSupport
from platform_ai_langgraph import map_agent_agui, workflow_as_agent


async def report(task: str) -> str:
    return await build_report(task)


app = FastAPI()
agent = workflow_as_agent(report, name="reporter")
map_agent_agui(app, agent=agent, path="/agui", a2ui=A2uiSupport())
```

Run an ACP agent from an editor by launching a script that calls `asyncio.run(serve_agent_acp(agent))`.

How the protocols are covered:

- **AG-UI**: `platform-ai` maps the neutral events to AG-UI run, text and tool-call events. Input messages become the conversation; client tools, state and context are ignored.
- **ACP**: `platform-ai` uses the `agent-client-protocol` SDK. Each prompt streams text as `agent_message_chunk` updates and tool calls as `tool_call` and `tool_call_update` updates; `cancel` stops the running prompt.
- **A2UI**: `A2uiSupport.instructions(base)` adds the catalog contract to the agent instructions. With `a2ui=` set, `<a2ui>` blocks in the answer are validated, removed from the text and sent as an AG-UI `ACTIVITY_SNAPSHOT` with `activityType="a2ui-surface"` and the A2UI operations as content. Rejected blocks are logged and dropped. Treat model output as untrusted: the client must render only components from its own catalog.

Deviations from the framework-native adapters:

- The neutral `AgentStreamer` contract replaces native adapters (`agent-framework-ag-ui`, `ag-ui-langgraph`, Pydantic AI `AGUIAdapter`). The Agent Framework adapter pins a FastAPI range that conflicts with the workspace, and one mapping keeps the three packages identical.
- A2UI over A2A `DataPart` and A2UI over ACP are not provided.
- Pydantic AI workflows are plain async functions. A `pydantic-graph` graph is supported by passing a function that runs it.
- A LangGraph agent made by `workflow_as_agent` answers with one message, because its single node returns the finished text.

## Orchestration support

| Orchestration | Pydantic AI | LangGraph               | Agent Framework |
| ------------- | ----------- | ----------------------- | --------------- |
| Normal        | yes         | yes                     | yes             |
| Sequential    | yes         | yes                     | yes             |
| Concurrent    | yes         | yes                     | yes             |
| Handoff       | yes         | yes (supervisor, swarm) | yes             |
| Group chat    | yes         | yes                     | yes             |
| Magentic      | not offered | not offered             | yes             |

## Limitations and pitfalls

- Azure OpenAI requires `api_version` in every package; a missing value raises `AIConfigurationError`.
- Pydantic AI has no A2A server and LangChain has none either; hosting uses the a2a-sdk helpers in `platform-ai`. Agent Framework's own A2A classes are used for the client side (`create_remote_agent`).
- `langchain-mcp-adapters` needs mcp 1.x, which conflicts with the workspace's mcp 2.x. `platform-ai-langgraph` converts MCP tools itself with the `fastmcp` client.
- Agent Framework has no SSE MCP transport; `create_mcp_tool` rejects it with `AIConfigurationError`. The tools connect when their agent first runs.
- Agent Framework handoff requires `per_service_call_history=True` on every participant (`require_per_service_call_history_persistence`). `build_agent` exposes it for that reason.
- Pydantic AI runs use `infer_name=False` so unnamed agents are not renamed after a local variable.
- Qdrant tests use the `:memory:` location, so no test in these packages needs Docker.

## Running the tests

```bash
uv run pytest --no-cov src/platform/ai src/platform/vectordb
uv run pytest --no-cov src/platform/ai-pydantic-ai src/platform/ai-langgraph src/platform/ai-agent-framework
```

Each framework package tests against a scripted fake model or client in its `conftest.py`, so no model server or API key is required. A2A and AG-UI tests run in process through `httpx.ASGITransport`; the ACP tests start the agent in a subprocess and talk to it over stdio.
