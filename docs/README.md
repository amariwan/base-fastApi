# Documentation

`base-fastApi` keeps the README as the entry point and moves depth into focused documents. Start with the intent that matches your task.

## Understand the system

| Document | What it answers |
| --- | --- |
| [Architecture overview](architecture/overview.md) | What the layers are, how a request moves, and which diagrams describe the system |
| [Service boundaries](architecture/service-boundaries.md) | How hexagonal/clean architecture is applied, and how services are discovered and registered |
| [Lifecycle](architecture/lifecycle.md) | What happens at startup and shutdown, including failure and cleanup guarantees |
| [Decisions and trade-offs](architecture/decisions.md) | Why the platform is a modular monolith, why Core is separate, and when to choose something else |

## Use and extend it

| Document | What it answers |
| --- | --- |
| [Quickstart](guides/quickstart.md) | Requirements, running the app, smoke tests, and the quality workflow |
| [Configuration](guides/configuration.md) | Settings, defaults, feature toggles, and environment files |
| [Creating a service](guides/create-service.md) | A complete, executable example from domain logic to registration |
| [Deployment](guides/deployment.md) | Docker, CI, runtime operations, and known constraints |

## Reference

| Document | What it answers |
| --- | --- |
| [Core modules](reference/core-modules.md) | What each `app.core` module owns and where its detailed README lives |
| [Security](reference/security.md) | JWT validation, RBAC, ACLs, tenant handling, and deployment responsibilities |
| [AI](reference/ai.md) | Core AI capabilities, provider model, and the safety boundary |

## Existing module documentation

These documents are maintained next to the code and remain authoritative for their modules:

- [Core platform overview](../src/app/core/README.md)
- [Core AI](../src/app/core/core_ai/README.md)
- [Core authentication](../src/app/core/core_auth/README.md)
- [Core database](../src/app/core/core_db/README.md)
- [Core storage](../src/app/core/core_storage/README.md)
- [Core cache](../src/app/core/core_cache/README.md)
- [Core channels](../src/app/core/core_channels/README.md)
- [Core email](../src/app/core/core_email/README.md)
- [Core users](../src/app/core/core_users/README.md)
- [Core logging](../src/app/core/core_logging/README.md)
- [Service development guide](../src/app/services/README.md)
- [Development setup (updated pointers)](Development_Setup/README.md)
- [Profiling middleware](Middleware/Profiler.md)

## Conventions

- Diagrams are Mermaid source so GitHub renders them and they stay reviewable in diffs.
- Commands are verified against the [Justfile](../Justfile) and project configuration before being documented.
- The code is the source of truth. If documentation and behavior disagree, treat it as a bug and report it.
