# AI Infrastructure

`app.core.core_ai` is the optional AI platform. It provides internal Python building blocks for business services; it registers no HTTP router and ships no product agents or prompts. The authoritative module documentation is [core_ai's README](../../src/app/core/core_ai/README.md).

AI is disabled by default (`AI_ENABLED=false`). Nothing is constructed until an AI-enabled adapter asks for a client.

## Capability map

| Area | Implemented |
| --- | --- |
| Providers | Ollama, generic OpenAI-compatible, OpenAI, Anthropic, Google, OpenRouter |
| Inference | Text generation, typed Pydantic output, async streaming with cancellation |
| Routing | Provider and model registries, capability-aware `ModelRouter`, optional fallback |
| Retrieval | Embedding service, chunking, ingestion, filtered similarity search via a `VectorStore` port |
| Agents | Reusable `AgentDefinition`, `AgentRuntime`, bounded run context |
| Tools | Explicit allowlists, trusted permissions, approval gates for tools marked `requires_approval` |
| MCP | Lazy HTTP(S) toolsets with endpoint-host policy and tool allowlists |
| Memory | Opt-in bounded in-memory conversation store, tenant-isolated |
| Workflows | Bounded execution, idempotent execution IDs, checkpoint status |
| Observability | Prompt-free `AIEvent`s, aggregate metrics, optional OpenTelemetry instrumentation |
| Evaluation | Deterministic exact-match datasets; `TestModel`/`TestEmbeddingModel` for offline tests |

## Architecture and safety boundary

```mermaid
flowchart TB
    subgraph SERVICE[Business service]
        PORT[Application port<br/>e.g. DocumentClassifier]
        ADP[Infrastructure adapter<br/>uses Core AI]
        DOMAIN[Domain and use cases<br/>no AI imports]
    end

    subgraph COREAI[Core AI]
        CLIENT[AIInferenceClient]
        ROUTER[ModelRouter]
        PREG[ProviderRegistry]
        MREG[ModelRegistry]
        AGENTS[AgentRuntime and ToolRegistry]
        MCP[MCP registry and filtered toolsets]
        KB[Ingestion and retrieval]
        OBS[Prompt-free observer and metrics]
        LIMITS[Limits and policy<br/>timeouts · concurrency · tokens · tool calls]
    end

    subgraph PROVIDERS[Model providers]
        OLLAMA[Ollama local]
        COMPAT[OpenAI-compatible]
        CLOUD[OpenAI · Anthropic · Google · OpenRouter]
    end

    VECTOR[(VectorStore port<br/>in-memory adapter)]
    EXT[External MCP servers]

    PORT -. implemented by .-> ADP
    ADP --> CLIENT
    DOMAIN --> PORT
    CLIENT --> ROUTER
    ROUTER --> MREG
    ROUTER --> PREG
    CLIENT --> LIMITS
    CLIENT --> AGENTS
    AGENTS --> MCP
    KB --> VECTOR
    CLIENT --> OBS
    PREG --> OLLAMA
    PREG --> COMPAT
    PREG --> CLOUD
    MCP --> EXT
```

The rule mirrors the rest of the platform: **Domain and Application never import Core AI or Pydantic AI.** A service defines its own port; an Infrastructure adapter implements it with Core AI. Prompts, RAG filters, business permissions, and product agents stay in the owning service.

## Provider and model model

- Providers are registered only when listed in `AI_ALLOWED_PROVIDERS` and constructed lazily.
- A provider is either `LOCAL` or `CLOUD`. Cloud providers require `AI_CLOUD_DATA_ALLOWED=true`.
- Models are declared explicitly (`AI_DEFAULT_MODEL`, `AI_DEFAULT_MODEL_CAPABILITIES`, `AI_MODELS`). Capabilities are never inferred from a model name; unknown support stays unknown.
- The router evaluates the explicit/default model first and only considers alternatives when policy allows fallback.
- There is no silent cloud fallback. `AI_CLOUD_FALLBACK_ENABLED` is a separate opt-in.

## Data movement

| Data | Default | Control |
| --- | --- | --- |
| Prompt to a local provider | Allowed when AI is enabled | `AI_ALLOWED_PROVIDERS`, endpoint validation |
| Prompt to a cloud provider | Blocked | `AI_CLOUD_DATA_ALLOWED=true` plus provider allowlist |
| Cloud fallback | Blocked | `AI_CLOUD_FALLBACK_ENABLED=true` |
| Prompt storage | Off | `AI_STORE_PROMPTS` |
| Response storage | Off | `AI_STORE_RESPONSES` |
| Telemetry content | Never included | Observer emits operation, provider/model, duration, usage, success, error type |
| Tracing | Off | `AI_TRACING_ENABLED`; content and request parameters stay disabled |
| Conversation history | Not persisted automatically | Opt-in in-memory store; durable storage is service-owned |

External custom and MCP endpoints require HTTPS plus an explicit host allowlist. Local/private endpoints may use HTTP. Tenant IDs must come from trusted application context, never from model output.

## Execution limits

`AIInferenceClient` enforces:

- request timeout (`AI_REQUEST_TIMEOUT_SECONDS`);
- maximum concurrency (`AI_MAX_CONCURRENT_REQUESTS`);
- input characters (`AI_MAX_INPUT_CHARS`);
- output tokens (`AI_MAX_OUTPUT_TOKENS`);
- tool calls (`AI_MAX_TOOL_CALLS`);
- model requests per run (`AI_MAX_MODEL_REQUESTS`).

Cancellation propagates and closes streaming contexts.

## Tools, approvals, and MCP

- `ToolRegistry` accepts Pydantic AI tools.
- Every run supplies an explicit tool allowlist and trusted permissions.
- A tool marked `requires_approval=True` additionally requires its name in `approved_tools`. Model text cannot grant approval.
- MCP servers must be HTTP(S) with a host policy and a non-empty tool allowlist. Server instructions, sampling, and elicitation are disabled by default.

## Not claimed

The implementation does not include:

- a persistent pgvector adapter (the `VectorStore` port exists; the shipped adapter is in-memory);
- a model reranker;
- a durable conversation or workflow-checkpoint repository;
- a scheduler;
- multi-agent or multimodal orchestration;
- a public inference API or SSE wire protocol.

Add these only for a concrete service requirement, preferably as service-owned adapters or reviewed migrations rather than new mandatory infrastructure.

## Local setup

```bash
# Start Ollama separately and pull a model, then:
AI_ENABLED=true
AI_DEFAULT_PROVIDER=ollama
AI_DEFAULT_MODEL=qwen3
AI_DEFAULT_MODEL_CAPABILITIES=streaming,structured_output,tool_calling
AI_ALLOWED_PROVIDERS=ollama
AI_OLLAMA_BASE_URL=http://localhost:11434/v1
```

Configuration does not prove the model is running. Verify the server and the pulled model separately.

## Usage

```python
from app.core.core_ai import AIRequest, get_ai_client

client = get_ai_client()
result = await client.generate(AIRequest(prompt="Summarize the incident."))
```

For a business integration, define a port in Application and implement it in Infrastructure (see the [Core AI README](../../src/app/core/core_ai/README.md#20-extension-guidance-for-business-services)).

## Testing

Unit tests use Pydantic AI test models, so they need no credentials or model server. Live provider tests must be separately marked integration tests and must not break offline CI. Config is in [Configuration](../guides/configuration.md#ai).
