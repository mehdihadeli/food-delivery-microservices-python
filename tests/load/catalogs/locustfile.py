"""Locust scenario for the Catalogs API.

Not collected by pytest: the file name does not match `test_*.py`. Run it on demand:

    uv run --group load locust -f tests/load/catalogs/locustfile.py --host http://127.0.0.1:8000

Set `CATALOGS_LOAD_BEARER_TOKEN` to a Keycloak access token for a reader to include
product reads. Without it only the public liveness probe runs, because product
routes answer 401 to anonymous callers.
"""

import os
from typing import Final

from locust import HttpUser, constant_pacing, task

LIVENESS_PATH: Final = "/alive"
PRODUCTS_PATH: Final = "/api/v1/products"
BEARER_ENV_VAR: Final = "CATALOGS_LOAD_BEARER_TOKEN"


class CatalogsUser(HttpUser):
    wait_time = constant_pacing(1)

    def on_start(self) -> None:
        token = os.environ.get(BEARER_ENV_VAR)
        self.headers = {"Authorization": f"Bearer {token}"} if token else {}

    @task(1)
    def liveness(self) -> None:
        with self.client.get(LIVENESS_PATH, name="GET /alive", catch_response=True) as response:
            if response.status_code != 200:
                response.failure(f"liveness returned {response.status_code}")

    @task(3)
    def list_products(self) -> None:
        if not self.headers:
            return
        with self.client.get(
            PRODUCTS_PATH,
            headers=self.headers,
            name="GET /api/v1/products",
            catch_response=True,
        ) as response:
            if response.status_code != 200:
                response.failure(f"product list returned {response.status_code}")
