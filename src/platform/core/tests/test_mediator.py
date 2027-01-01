import importlib
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from mediatr import __behaviors__, __handlers__

from platform_abstractions.commands import Command, TxRequest
from platform_abstractions.queries import Query
from platform_core.behaviors import DiagnosticsBehavior, LoggingBehavior, request_kind
from platform_core.mediator import (
    MediatorCommandBus,
    MediatorQueryBus,
    ScopedMediator,
    register_behaviors,
    register_handlers,
    register_handlers_from_package,
    reset_mediator_registry,
)
from platform_core.resolver import FactoryResolver


@dataclass
class Greet(Command[str]):
    name: str


@dataclass
class Whoami(Query[str]):
    pass


@dataclass
class TxGreet(Command[str], TxRequest):
    name: str


class Trace:
    entries: list[str]

    def __init__(self) -> None:
        self.entries = []


trace = Trace()


class GreetHandler:
    async def handle(self, command: Greet) -> str:
        trace.entries.append("handler")
        return f"hello {command.name}"


class TxGreetHandler:
    async def handle(self, command: TxGreet) -> str:
        trace.entries.append("handler")
        return command.name


class WhoamiHandler:
    async def handle(self, query: Whoami) -> str:
        return "me"


class OuterBehavior:
    async def handle(self, request: Any, call_next: Any) -> Any:
        trace.entries.append("outer:before")
        response = await call_next()
        trace.entries.append("outer:after")
        return response


class InnerBehavior:
    async def handle(self, request: Any, call_next: Any) -> Any:
        trace.entries.append("inner")
        return await call_next()


class TxBehavior:
    async def handle(self, request: TxRequest, call_next: Any) -> Any:
        trace.entries.append("tx")
        return await call_next()


class FailingHandler:
    async def handle(self, command: Greet) -> str:
        message = "kaput"
        raise RuntimeError(message)


@pytest.fixture(autouse=True)
def reset_trace() -> None:
    trace.entries.clear()


def make_mediator() -> ScopedMediator:
    return ScopedMediator(FactoryResolver())


async def should_return_response_when_sending_command_through_command_bus() -> None:
    register_handlers(GreetHandler)

    result = await MediatorCommandBus(make_mediator()).send(Greet(name="Ada"))

    assert result == "hello Ada"


async def should_return_response_when_sending_query_through_query_bus() -> None:
    register_handlers(WhoamiHandler)

    assert await MediatorQueryBus(make_mediator()).send(Whoami()) == "me"


async def should_run_behaviors_in_registration_order_when_pipeline_has_several() -> None:
    register_handlers(GreetHandler)
    register_behaviors(OuterBehavior, InnerBehavior)

    await make_mediator().send(Greet(name="x"))

    assert trace.entries == ["outer:before", "inner", "handler", "outer:after"]


async def should_apply_marker_behavior_only_when_request_is_subclass() -> None:
    register_handlers(GreetHandler, TxGreetHandler)
    register_behaviors(OuterBehavior, TxBehavior)

    await make_mediator().send(Greet(name="x"))
    plain = list(trace.entries)
    trace.entries.clear()
    await make_mediator().send(TxGreet(name="x"))

    assert "tx" not in plain
    assert trace.entries == ["outer:before", "tx", "handler", "outer:after"]


async def should_resolve_handler_dependencies_when_using_custom_factory() -> None:
    class Salutation:
        value = "yo"

    class DependentHandler:
        def __init__(self, salutation: Salutation) -> None:
            self._salutation = salutation

        async def handle(self, command: Greet) -> str:
            return f"{self._salutation.value} {command.name}"

    register_handlers(DependentHandler)
    resolver = FactoryResolver({DependentHandler: lambda: DependentHandler(Salutation())})

    assert await ScopedMediator(resolver).send(Greet(name="Bo")) == "yo Bo"


async def should_log_and_reraise_when_handler_fails(caplog: pytest.LogCaptureFixture) -> None:
    register_handlers(FailingHandler)
    register_behaviors(LoggingBehavior)

    with caplog.at_level("INFO"), pytest.raises(RuntimeError, match="kaput"):
        await make_mediator().send(Greet(name="x"))

    assert "Failed handling Greet" in caplog.text


async def should_log_completion_when_handler_succeeds(caplog: pytest.LogCaptureFixture) -> None:
    register_handlers(GreetHandler)
    register_behaviors(LoggingBehavior)

    with caplog.at_level("INFO"):
        await make_mediator().send(Greet(name="x"))

    assert "Handled Greet" in caplog.text


def should_classify_requests_when_building_telemetry() -> None:
    assert request_kind(Greet(name="x")) == "command"
    assert request_kind(Whoami()) == "query"
    assert request_kind(object()) == "request"


async def should_pass_response_through_when_diagnostics_behavior_wraps_request() -> None:
    register_handlers(GreetHandler)
    register_behaviors(DiagnosticsBehavior)

    resolver = FactoryResolver({DiagnosticsBehavior: DiagnosticsBehavior})

    assert await ScopedMediator(resolver).send(Greet(name="x")) == "hello x"


SCANNED_HANDLERS_SOURCE = textwrap.dedent(
    """
    from dataclasses import dataclass
    from typing import Any

    from platform_abstractions.commands import Command
    from platform_abstractions.events import EventHandler
    from platform_abstractions.queries import Query


    @dataclass
    class ScannedCreate(Command[str]):
        name: str


    class ScannedCreateHandler:
        async def handle(self, command: ScannedCreate) -> str:
            return command.name


    @dataclass
    class ScannedGet(Query[str]):
        pass


    class ScannedGetHandler:
        async def handle(self, query: ScannedGet) -> str:
            return "got"


    @dataclass
    class ScannedEvent:
        name: str


    class ScannedEventHandler(EventHandler[ScannedEvent]):
        async def handle(self, event: ScannedEvent) -> None:
            return None


    class ScannedBehavior:
        async def handle(self, request: Any, call_next: Any) -> Any:
            return await call_next()
    """
)

NESTED_HANDLERS_SOURCE = textwrap.dedent(
    """
    from dataclasses import dataclass

    from platform_abstractions.queries import Query


    @dataclass
    class NestedGet(Query[int]):
        pass


    class NestedGetHandler:
        async def handle(self, query: NestedGet) -> int:
            return 1
    """
)


def write_scanned_package(root: Path, name: str) -> None:
    package = root / name
    (package / "nested").mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    (package / "handlers.py").write_text(SCANNED_HANDLERS_SOURCE, encoding="utf-8")
    (package / "nested" / "__init__.py").write_text("", encoding="utf-8")
    (package / "nested" / "handlers.py").write_text(NESTED_HANDLERS_SOURCE, encoding="utf-8")


def should_register_command_and_query_handlers_when_scanning_package_recursively(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_scanned_package(tmp_path, "scanned_register")
    monkeypatch.syspath_prepend(str(tmp_path))
    package = importlib.import_module("scanned_register")
    handlers = importlib.import_module("scanned_register.handlers")
    nested = importlib.import_module("scanned_register.nested.handlers")

    register_handlers_from_package(package)

    assert __handlers__[handlers.ScannedCreate] is handlers.ScannedCreateHandler
    assert __handlers__[handlers.ScannedGet] is handlers.ScannedGetHandler
    assert __handlers__[nested.NestedGet] is nested.NestedGetHandler


def should_skip_event_handlers_and_behaviors_when_scanning_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_scanned_package(tmp_path, "scanned_skip")
    monkeypatch.syspath_prepend(str(tmp_path))
    package = importlib.import_module("scanned_skip")
    handlers = importlib.import_module("scanned_skip.handlers")

    register_handlers_from_package(package)

    assert handlers.ScannedEvent not in __handlers__
    assert handlers.ScannedBehavior not in __behaviors__
    assert handlers.ScannedBehavior not in __handlers__.values()


ABSTRACT_HANDLER_SOURCE = textwrap.dedent(
    """
    from abc import ABC, abstractmethod
    from dataclasses import dataclass

    from platform_abstractions.commands import Command


    @dataclass
    class ScannedAbstract(Command[str]):
        name: str


    class ScannedAbstractHandler(ABC):
        @abstractmethod
        async def handle(self, command: ScannedAbstract) -> str: ...
    """
)

CONFLICT_COMMAND_SOURCE = textwrap.dedent(
    """
    from dataclasses import dataclass

    from platform_abstractions.commands import Command


    @dataclass
    class ScannedConflict(Command[str]):
        name: str
    """
)

CONFLICT_HANDLER_SOURCE = textwrap.dedent(
    """
    from .commands import ScannedConflict


    class {name}:
        async def handle(self, command: ScannedConflict) -> str:
            return command.name
    """
)


def write_package_modules(root: Path, name: str, modules: dict[str, str]) -> None:
    package = root / name
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("", encoding="utf-8")
    for filename, source in modules.items():
        (package / filename).write_text(source, encoding="utf-8")


def should_skip_abstract_handlers_when_scanning_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_package_modules(tmp_path, "scanned_abstract", {"handlers.py": ABSTRACT_HANDLER_SOURCE})
    monkeypatch.syspath_prepend(str(tmp_path))
    package = importlib.import_module("scanned_abstract")
    handlers = importlib.import_module("scanned_abstract.handlers")

    register_handlers_from_package(package)

    assert handlers.ScannedAbstract not in __handlers__


def should_register_handlers_again_when_package_is_scanned_after_reset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_scanned_package(tmp_path, "scanned_repeat")
    monkeypatch.syspath_prepend(str(tmp_path))
    package = importlib.import_module("scanned_repeat")
    handlers = importlib.import_module("scanned_repeat.handlers")

    register_handlers_from_package(package)
    register_handlers_from_package(package)
    reset_mediator_registry()
    register_handlers_from_package(package)

    assert __handlers__[handlers.ScannedCreate] is handlers.ScannedCreateHandler


def should_raise_value_error_when_two_handlers_claim_same_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_package_modules(
        tmp_path,
        "scanned_conflict",
        {
            "commands.py": CONFLICT_COMMAND_SOURCE,
            "first.py": CONFLICT_HANDLER_SOURCE.format(name="FirstConflictHandler"),
            "second.py": CONFLICT_HANDLER_SOURCE.format(name="SecondConflictHandler"),
        },
    )
    monkeypatch.syspath_prepend(str(tmp_path))
    package = importlib.import_module("scanned_conflict")

    with pytest.raises(ValueError, match="ScannedConflict already has handler"):
        register_handlers_from_package(package)
