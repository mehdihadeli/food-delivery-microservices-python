"""Command line entry point: `catalogs serve`, `catalogs migrate`."""

import asyncio
from logging import getLogger
from typing import Annotated

import typer
import uvicorn

from catalogs.db import is_database_up_to_date, upgrade_database
from catalogs.seeding import seed_database
from catalogs.settings import CatalogsSettings
from platform_web import is_production

logger = getLogger(__name__)

app = typer.Typer(help="Catalogs service commands.", no_args_is_help=True)


@app.command()
def serve(
    host: Annotated[str, typer.Option(help="Interface to bind.")] = "127.0.0.1",
    port: Annotated[int, typer.Option(help="Port to listen on.", min=1, max=65535)] = 8000,
) -> None:
    """Run the HTTP API."""
    uvicorn.run("catalogs.main:create_app", factory=True, host=host, port=port)


@app.command()
def migrate(
    *,
    check: Annotated[
        bool,
        typer.Option(help="Only report whether the database is at the latest migration."),
    ] = False,
) -> None:
    """Upgrade the database to the latest migration, or check that it already is."""
    options = CatalogsSettings().postgres_options()
    if check:
        if asyncio.run(is_database_up_to_date(options)):
            typer.echo("Database is up to date.")
            return
        typer.echo("Database is not at the latest migration.", err=True)
        raise typer.Exit(code=1)
    asyncio.run(upgrade_database(options))
    typer.echo("Database is up to date.")


@app.command()
def seed() -> None:
    """Insert sample reference and product rows that are not already present.

    Refuses to run in production and never runs on application startup. Existing rows
    are left unchanged, so repeated runs are safe.
    """
    settings = CatalogsSettings()
    if is_production(settings.environment):
        logger.error("Refusing to seed sample data in the production environment")
        typer.echo("Refusing to seed: the environment is Production.", err=True)
        raise typer.Exit(code=1)
    inserted = asyncio.run(seed_database(settings.postgres_options()))
    typer.echo(f"Seeded {inserted} sample rows.")
