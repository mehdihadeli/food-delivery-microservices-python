# Observability

`src/platform/opentelemetry` (`platform_opentelemetry`) configures OpenTelemetry tracing, metrics, and logs for the apps. It exports over OTLP, so a collector must be running to receive data.

## Settings

Configured through `OpenTelemetryOptions` (pydantic-settings) with the `TELEMETRY_` prefix and `__` for nested fields such as `TELEMETRY_OTLP__ENDPOINT`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `TELEMETRY_SERVICE_NAME` | unset (`unknown-service`) | Resource `service.name`. |
| `TELEMETRY_SERVICE_VERSION` | `unknown` | Resource `service.version`. |
| `TELEMETRY_ENVIRONMENT` | `development` | Resource deployment environment. Exporters are skipped for `test` and `testing`. |
| `TELEMETRY_ENABLED` | `true` | Master switch for all exporters. |
| `TELEMETRY_OTLP__ENABLED` | `true` | Send telemetry over OTLP. |
| `TELEMETRY_OTLP__ENDPOINT` | unset | Collector URL. When unset, `OTEL_EXPORTER_OTLP_ENDPOINT` is used, then the protocol default. |
| `TELEMETRY_USE_CONSOLE_EXPORTER` | `false` | Also print spans, metrics, and logs to the console. |

## Usage

```python
from platform_opentelemetry import configure_telemetry, instrument_fastapi

telemetry = configure_telemetry()
instrument_fastapi(app)
# ... run the app ...
telemetry.shutdown()
```

`configure_telemetry` builds the tracer, meter, and logger providers from
`OpenTelemetryOptions`. Pass `install_global=False` in tests so the
process-wide OpenTelemetry providers are not set. Call `shutdown` on exit so
pending spans and logs are flushed.

## Collector

The collector configuration lives in `docker/otel-collector/config.yaml` and receives OTLP on port 4317. The `otel-collector` service is defined in the root `compose.yaml` and in `deployments/docker-compose/docker-compose.yaml`.

Start the collector only:

```bash
docker compose up -d otel-collector
```

Stop it and keep its data:

```bash
docker compose stop otel-collector
```

Do not remove volumes (`down -v`) without explicit approval. No `just` recipe wraps these commands yet.

The collector configuration has not been validated against a running collector in this environment. Check the startup logs after the first run.

## Tests

```bash
just test src/platform/opentelemetry/tests --no-cov
```
