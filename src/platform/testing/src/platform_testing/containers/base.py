"""Common lifecycle of a throw-away infrastructure container."""

from abc import ABC, abstractmethod
from logging import getLogger
from typing import ClassVar

logger = getLogger(__name__)


class DockerUnavailableError(RuntimeError):
    """Raised when a container cannot be started (usually: Docker is not running)."""


class ContainerFixture(ABC):
    """Starts one container, exposes its connection settings and resets its state.

    Starting is synchronous (testcontainers is); `SharedFixture` starts several fixtures in
    worker threads so they boot in parallel.
    """

    name: ClassVar[str]

    def __init__(self, image: str) -> None:
        self._image = image
        self._started = False

    @property
    def image(self) -> str:
        return self._image

    @property
    def started(self) -> bool:
        return self._started

    def start(self) -> None:
        """Starts the container.

        Raises:
            DockerUnavailableError: When the container does not come up.
        """
        try:
            self._start()
        except Exception as error:
            logger.warning("Container %s (%s) failed to start: %s", self.name, self._image, error)
            # A container can be created before its readiness wait fails; remove it so it
            # does not keep running after the test session.
            self._stop_after_failed_start()
            message = f"Could not start the {self.name} container ({self._image}): {error}"
            raise DockerUnavailableError(message) from error
        self._started = True

    def _stop_after_failed_start(self) -> None:
        try:
            self._stop()
        except Exception:
            logger.warning(
                "Container %s failed to clean up after a failed start", self.name, exc_info=True
            )

    def stop(self) -> None:
        if not self._started:
            return
        self._started = False
        try:
            self._stop()
        except Exception:
            logger.warning("Container %s failed to stop cleanly", self.name, exc_info=True)

    @property
    @abstractmethod
    def connection_string(self) -> str:
        """Connection string/URL reachable from the test process."""

    @abstractmethod
    def environment(self) -> dict[str, str]:
        """Environment variables that point the application at this container."""

    @abstractmethod
    async def reset(self) -> None:
        """Removes all data written by a test while keeping the schema/definitions."""

    @abstractmethod
    def _start(self) -> None: ...

    @abstractmethod
    def _stop(self) -> None: ...
