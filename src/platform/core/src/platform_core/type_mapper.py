"""Registry that maps stable wire names to Python types.

Messages and events cross process boundaries by name, so a refactor that moves a class
must not break stored or in-flight payloads. Only registered types can be resolved from a
name, which also prevents a payload from selecting an arbitrary class to instantiate.
"""

from collections.abc import Iterable
from threading import RLock


class TypeMapper:
    """Bidirectional name <-> type registry, safe to share between threads."""

    def __init__(self) -> None:
        self._by_name: dict[str, type] = {}
        self._by_type: dict[type, str] = {}
        self._lock = RLock()

    def register(self, value_type: type, name: str | None = None) -> str:
        """Registers `value_type` under `name` (default: `module.QualName`) and returns the name.

        Raises:
            ValueError: If the name is already bound to a different type.
        """
        resolved = name or f"{value_type.__module__}.{value_type.__qualname__}"
        with self._lock:
            existing = self._by_name.get(resolved)
            if existing is not None and existing is not value_type:
                message = f"Type name '{resolved}' is already registered for {existing!r}."
                raise ValueError(message)
            self._by_name[resolved] = value_type
            self._by_type.setdefault(value_type, resolved)
        return resolved

    def register_all(self, value_types: Iterable[type]) -> None:
        for value_type in value_types:
            self.register(value_type)

    def register_subclasses(self, base: type) -> None:
        """Registers every currently imported (transitive) subclass of `base`."""
        pending = list(base.__subclasses__())
        while pending:
            current = pending.pop()
            self.register(current)
            pending.extend(current.__subclasses__())

    def name_of(self, value_type: type) -> str:
        """Returns the registered name, registering the default name on first use."""
        with self._lock:
            existing = self._by_type.get(value_type)
        return existing if existing is not None else self.register(value_type)

    def type_of(self, name: str) -> type:
        """Returns the type registered as `name`.

        Raises:
            KeyError: If no type has been registered under the name.
        """
        with self._lock:
            try:
                return self._by_name[name]
            except KeyError:
                message = f"No type is registered under '{name}'."
                raise KeyError(message) from None

    def try_type_of(self, name: str) -> type | None:
        with self._lock:
            return self._by_name.get(name)

    def is_registered(self, value_type: type) -> bool:
        with self._lock:
            return value_type in self._by_type


default_type_mapper = TypeMapper()
"""Process-wide mapper used by events and messages unless a custom one is supplied."""
