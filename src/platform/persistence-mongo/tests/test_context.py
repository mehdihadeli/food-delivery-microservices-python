"""Context: command queue, transactions, standalone fallback and the transient-error retry."""

import pytest

from platform_persistence_mongo.context import MongoDbContext, TransactionSupport


def _recorder(log: list[str], name: str):
    async def command(session) -> None:
        log.append(f"{name}:{'tx' if session is not None else 'plain'}")

    return command


async def should_run_commands_in_order_and_empty_the_queue_when_saving(context) -> None:
    log: list[str] = []
    context.add_command(_recorder(log, "a"))
    context.add_command(_recorder(log, "b"))

    assert context.pending_commands == 2
    assert await context.save_changes() == 2
    assert await context.save_changes() == 0
    assert log == ["a:plain", "b:plain"]


async def should_not_run_a_failed_command_twice_when_saving_again(context) -> None:
    log: list[str] = []

    async def failing(session) -> None:
        log.append("failing")
        message = "boom"
        raise RuntimeError(message)

    context.add_command(failing)
    context.add_command(_recorder(log, "after"))

    with pytest.raises(RuntimeError, match="boom"):
        await context.save_changes()
    await context.save_changes()

    assert log == ["failing"]


async def should_start_a_session_transaction_when_beginning_on_a_replica_set(
    context, mongo
) -> None:
    await context.begin_transaction()

    assert context.has_active_transaction is True
    assert context.session is mongo.sessions[0]
    assert mongo.sessions[0].events == ["start"]


async def should_not_start_another_transaction_when_one_is_active(context, mongo) -> None:
    await context.begin_transaction()
    await context.begin_transaction()

    assert len(mongo.sessions) == 1


async def should_run_commands_in_the_session_when_a_transaction_is_active(context) -> None:
    log: list[str] = []
    await context.begin_transaction()
    context.add_command(_recorder(log, "a"))

    await context.save_changes()

    assert log == ["a:tx"]


async def should_commit_and_close_the_session_when_committing(context, mongo) -> None:
    await context.begin_transaction()

    await context.commit_transaction()

    assert mongo.sessions[0].events == ["start", "commit", "end"]
    assert context.session is None
    assert context.has_active_transaction is False


async def should_abort_close_and_drop_pending_work_when_rolling_back(context, mongo) -> None:
    log: list[str] = []
    await context.begin_transaction()
    context.add_command(_recorder(log, "a"))
    context.track(object())

    await context.rollback_transaction()

    assert mongo.sessions[0].events == ["start", "abort", "end"]
    assert context.pending_commands == 0
    assert context.tracked == ()


async def should_drop_pending_work_when_rolling_back_without_a_transaction(context) -> None:
    context.add_command(_recorder([], "a"))

    await context.rollback_transaction()

    assert context.pending_commands == 0


async def should_track_each_entity_once_when_tracking(context) -> None:
    entity = object()

    context.track(entity)
    context.track(entity)

    assert context.tracked == (entity,)


async def should_use_a_logical_transaction_when_the_server_is_standalone(
    standalone_mongo, make_context
) -> None:
    context = make_context(standalone_mongo)

    await context.begin_transaction()

    assert context.has_active_transaction is True
    assert context.session is None
    assert standalone_mongo.sessions == []
    await context.commit_transaction()
    assert context.has_active_transaction is False


async def should_run_commands_without_a_session_when_the_server_is_standalone(
    standalone_mongo, make_context
) -> None:
    context = make_context(standalone_mongo)
    log: list[str] = []

    async def action() -> str:
        context.add_command(_recorder(log, "a"))
        return "done"

    assert await context.execute_transactional(action) == "done"
    assert log == ["a:plain"]
    assert standalone_mongo.sessions == []


async def should_clear_queued_commands_when_a_standalone_action_fails(
    standalone_mongo, make_context
) -> None:
    context = make_context(standalone_mongo)

    async def action() -> None:
        context.add_command(_recorder([], "a"))
        message = "boom"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError, match="boom"):
        await context.execute_transactional(action)

    assert context.pending_commands == 0
    assert context.has_active_transaction is False


async def should_write_in_one_transaction_when_executing_transactionally(context, mongo) -> None:
    log: list[str] = []

    async def action() -> str:
        context.add_command(_recorder(log, "a"))
        return "done"

    assert await context.execute_transactional(action) == "done"
    assert log == ["a:tx"]
    assert mongo.sessions[0].events == ["start", "commit", "end"]


async def should_abort_when_the_action_fails_inside_a_transaction(context, mongo) -> None:
    async def action() -> None:
        context.add_command(_recorder([], "a"))
        message = "boom"
        raise RuntimeError(message)

    with pytest.raises(RuntimeError, match="boom"):
        await context.execute_transactional(action)

    assert mongo.sessions[0].events == ["start", "abort", "end"]
    assert context.pending_commands == 0


async def should_not_repeat_commands_when_the_driver_retries_the_transaction(
    make_context, mongo
) -> None:
    mongo.transient_failures = 1
    context = make_context(mongo)
    log: list[str] = []
    attempts = 0

    async def action() -> int:
        nonlocal attempts
        attempts += 1
        context.add_command(_recorder(log, f"attempt{attempts}"))
        return attempts

    assert await context.execute_transactional(action) == 2
    assert log == ["attempt1:tx", "attempt2:tx"]
    assert mongo.sessions[0].attempts == 2


async def should_run_the_action_directly_when_a_transaction_is_already_active(
    context, mongo
) -> None:
    await context.begin_transaction()

    async def action() -> str:
        return "nested"

    assert await context.execute_transactional(action) == "nested"
    assert len(mongo.sessions) == 1


async def should_ask_the_server_once_when_checking_transaction_support(mongo) -> None:
    support = TransactionSupport()

    assert await support.is_supported(mongo) is True
    assert await support.is_supported(mongo) is True
    assert mongo.hello_calls == 1


async def should_recognize_a_sharded_cluster_when_checking_transaction_support(mongo) -> None:
    mongo.hello = {"msg": "isdbgrid"}

    assert await TransactionSupport().is_supported(mongo) is True


async def should_report_standalone_servers_as_unsupported_and_warn(
    standalone_mongo, caplog
) -> None:
    with caplog.at_level("WARNING"):
        assert await TransactionSupport().is_supported(standalone_mongo) is False

    assert "standalone server" in caplog.text


async def should_share_the_support_probe_between_contexts_when_one_is_passed(mongo) -> None:
    support = TransactionSupport()

    await MongoDbContext(mongo, mongo, support).begin_transaction()
    await MongoDbContext(mongo, mongo, support).begin_transaction()

    assert mongo.hello_calls == 1
