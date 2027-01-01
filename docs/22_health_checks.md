# Health Checks

`platform_health_check` provides liveness and readiness routes built from named, tagged checks.

## Endpoints

| Method | Path      | Checks run      | Healthy            | Unhealthy           |
| ------ | --------- | --------------- | ------------------ | ------------------- |
| GET    | `/health` | All checks      | `200` plain text   | `503` plain text    |
| GET    | `/alive`  | `live`-tagged   | `200` plain text   | `503` plain text    |

A detailed JSON report is served only to hosts listed in the `ui_urls`
option, and is hidden from other `Host` headers, because it names dependencies.

Keep health routes off any public gateway route if the check output is sensitive.

## Usage

```python
from platform_health_check import (
    CallableCheck,
    HealthCheckOptions,
    create_default_service,
    create_health_router,
)

service = create_default_service(HealthCheckOptions())
service.register(CallableCheck("database", database_ready, tags=("ready",)))
app.include_router(create_health_router(service, HealthCheckOptions()))
```

A check is a `HealthCheck` subclass with an async `check()` method. For a
simple probe, wrap an async callable that returns `False` when unhealthy:
`CallableCheck("database", probe, tags=("ready",))`. Built-in checks include
`SqlAlchemyCheck`, `PingCheck`, `TcpConnectCheck`, `HttpEndpointCheck`, and
`ResourceUtilizationCheck`.

`HealthCheckOptions` sets the paths: readiness runs every check at
`health_path` (default `/health`), and liveness runs only checks tagged `live`
at `alive_path` (default `/alive`). Both return plain-text status. The
liveness check tagged `live` must not depend on external services.

## Catalogs API

`src/services/catalogs/src/catalogs/app.py` builds the service with `create_default_service(health_options)`. `shared/extensions/web_application/infrastructure.py` maps the default routes with `map_default_health_checks`. `shared/extensions/host_application_builder/storage.py` registers a `postgres` `CallableCheck` that resolves the database from the Dishka container. Redis and RabbitMQ checks are registered in `shared/extensions/host_application_builder/infrastructure.py`.

## Checking locally

```bash
curl -i http://localhost:8000/alive
curl -i http://localhost:8000/health
```

Stop the database and call `/health` again to confirm the `503` response. `/alive` should stay `200` because it runs only `live`-tagged checks.
