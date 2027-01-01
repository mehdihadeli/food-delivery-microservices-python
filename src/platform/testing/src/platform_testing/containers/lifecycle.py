"""Starts and force-removes throw-away test containers, even after failed or interrupted runs."""

import atexit
from logging import getLogger
from threading import Lock

from testcontainers.core.container import DockerContainer

logger = getLogger(__name__)

_live: dict[int, DockerContainer] = {}
_lock = Lock()


def start_container(container: DockerContainer) -> DockerContainer:
    """Starts the container and tracks it; removes it again when the start fails."""
    with _lock:
        _live[id(container)] = container
    try:
        container.start()
    except BaseException:
        remove_container(container)
        raise
    return container


def remove_container(container: DockerContainer) -> None:
    """Force-stops the container and deletes its anonymous volumes. Safe to call repeatedly."""
    with _lock:
        _live.pop(id(container), None)
    try:
        container.stop(force=True, delete_volume=True)
    except Exception:  # noqa: BLE001 - best-effort cleanup must not mask the test's own error
        logger.warning("Container %s did not stop cleanly; forcing removal", container.image)
        try:
            container.get_wrapped_container().remove(force=True, v=True)
        except Exception:
            logger.warning("Could not remove container %s", container.image, exc_info=True)


def remove_started_containers() -> None:
    """Removes every container this process started and has not removed yet."""
    with _lock:
        containers = list(_live.values())
    for container in containers:
        remove_container(container)


atexit.register(remove_started_containers)
