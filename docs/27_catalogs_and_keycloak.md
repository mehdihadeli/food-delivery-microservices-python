# Catalogs and Keycloak

This guide covers running the Catalogs API locally against Keycloak, the realm roles it expects, and how requests are authorized. The Catalogs routes are in `src/services/catalogs`.

## Local services

Start the infrastructure, which includes Keycloak and PostgreSQL:

```bash
just infra-up
```

Keycloak listens on `http://localhost:8080` by default (`KEYCLOAK_PORT`). Its management interface serves `/health` and `/metrics` on the host port `KEYCLOAK_MANAGEMENT_PORT` (default `9080`, container port 9000). Compose requires every Keycloak password in `.env`; copy the placeholders from `.env.example` and set real values. Never commit `.env`.

## Realm and client

The realm file is [food-delivery-microservices-realm.json](../deployments/docker-compose/configs/food-delivery-microservices-realm.json). It defines:

| Item | Value |
| --- | --- |
| Realm | `food-delivery-microservices` |
| Catalogs client | `catalogs-microservice-client` |
| Read role | `catalogs:read` |
| Write role | `catalogs:write` |
| Read-write role | `catalogs:read-write` |
| Seeded users | `app-admin` (read and write), `app-user` (read only) |

`app-user` receives `403 Forbidden` on product writes. Passwords come from `KEYCLOAK_APP_ADMIN_PASSWORD` and `KEYCLOAK_APP_USER_PASSWORD`.

## Catalogs settings

The Catalogs API reads its Keycloak settings from `KEYCLOAK_*` variables through `platform_security`. Compose sets them for the containerized API:

| Variable | Compose value | Purpose |
| --- | --- | --- |
| `KEYCLOAK_SERVER_URL` | `http://keycloak:8080` | Back-channel URL used to fetch signing keys and the token endpoint. |
| `KEYCLOAK_REALM` | `food-delivery-microservices` | Realm name. |

The expected audience is fixed in code to `catalogs-microservice-client` and is not read from the environment. Tokens are validated against the issuer `http://localhost:8080/realms/food-delivery-microservices` for local runs.

For a local API run outside compose, set `KEYCLOAK_SERVER_URL` to `http://localhost:8080`. Tokens issued through `localhost` carry the `http://localhost:8080` issuer, which the validator expects.

## Authorization

Requests send a bearer token:

```http
Authorization: Bearer <access-token>
```

The token is validated for signature, issuer, audience, and lifetime. Claims map to a principal. The dependencies are defined in [authorization.py](../src/services/catalogs/src/catalogs/shared/extensions/host_application_builder/authorization.py):

- `CATALOGS_READ` accepts `catalogs:read`, `catalogs:read-write`, or `admin`. Read endpoints use it.
- `CATALOGS_WRITE` accepts `catalogs:write`, `catalogs:read-write`, or `admin`. Write endpoints use it.

An invalid or missing token returns `401`. A valid token without an accepted role returns `403`.

## Load test token

The Locust scenario in `tests/load/catalogs` calls the product list endpoint with a bearer token read from `CATALOGS_LOAD_BEARER_TOKEN`. Export a read-capable token before running it:

```bash
just load-catalogs --help
just load-catalogs -u 10 -r 2 -t 1m --headless
```

The scenario targets `http://127.0.0.1:8000`, so start the API first with `just dev`. Keep the token in the environment only, never in a file under source control.

## Checks

- `just infra-logs keycloak` shows whether Keycloak is ready.
- `just dev` starts the Catalogs API on `127.0.0.1:8000`.
- A request without a token should return `401`. A token with only `catalogs:read` should receive `403` on a write endpoint.

See also [16_sqlalchemy.md](16_sqlalchemy.md) for database setup and [15_just_tasks.md](15_just_tasks.md) for the recipes.
