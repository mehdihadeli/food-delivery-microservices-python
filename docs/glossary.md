# Glossary

**Command (request)**: a request that changes state, such as `CreateProduct`.
Here it is any class that extends `GenericQuery[T]` from `mediatr`.

**Behavior**: a function that wraps request handling in the mediator, for
example logging. Here it is `logging_behavior` from `platform-core`.

**Dependency group**: development-only dependencies in `[dependency-groups]`,
such as `test` or `lint`. They are not published with packages.

**Domain event**: a fact that already happened, such as `ProductCreated`,
published by `EventPublisher` after a handler succeeds.

**Handler**: the single class that processes one request type.

**Lock file (`uv.lock`)**: the exact resolved versions for every workspace
member. CI installs from it with `--locked`.

**Mediator**: routes each request to its one handler and runs the behavior
pipeline around it. This project uses the `mediatr` package.

**Problem details**: RFC 9457 JSON error responses with the media type
`application/problem+json`.

**prek**: a fast, pre-commit-compatible hook runner written in Rust.

**Vertical slice**: a feature folder that contains its own request, handler,
endpoint, and events, instead of spreading them across layers.

**Workspace**: a set of projects managed together by uv, sharing one
environment and one lock file.

**Workspace member**: a project listed under `[tool.uv.workspace] members`.
Here, every folder in `src/services/` and `src/platform/`.

**`package = false`**: tells uv the root project is a container only and must
not be installed or built.

**`ty`**: Astral's type checker, configured under `[tool.ty]`.
