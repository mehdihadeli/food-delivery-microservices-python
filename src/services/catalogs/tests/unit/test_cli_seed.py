import pytest
from typer.testing import CliRunner

from catalogs import cli
from catalogs.cli import app


def should_exit_non_zero_without_writing_when_environment_is_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: list[object] = []

    def fail_if_seeding(options: object) -> int:
        called.append(options)
        return 0

    monkeypatch.setattr(cli, "seed_database", fail_if_seeding)

    result = CliRunner().invoke(app, ["seed"], env={"APP_ENVIRONMENT": "Production"})

    assert result.exit_code == 1
    assert "Refusing to seed" in result.output
    assert called == []


def should_refuse_by_default_when_environment_is_unset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: list[object] = []

    def fail_if_seeding(options: object) -> int:
        called.append(options)
        return 0

    monkeypatch.setattr(cli, "seed_database", fail_if_seeding)
    monkeypatch.delenv("APP_ENVIRONMENT", raising=False)

    result = CliRunner().invoke(app, ["seed"])

    assert result.exit_code == 1
    assert called == []


def should_register_seed_command_when_cli_is_loaded() -> None:
    result = CliRunner().invoke(app, ["seed", "--help"])

    assert result.exit_code == 0
    assert "sample" in result.output.lower()
