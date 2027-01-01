"""Explicit loading of local environment files."""

from os import PathLike

from dotenv import load_dotenv


def load_environment(path: str | PathLike[str] = ".env", *, override: bool = False) -> bool:
    """Load a dotenv file into the process environment without overriding existing values.

    Paths are relative to the current working directory. Missing files are ignored.
    Pass ``override=True`` only when file values should replace environment variables.
    Returns the result of ``python-dotenv``; loading can also be disabled via its
    ``PYTHON_DOTENV_DISABLED`` environment variable.
    """
    return load_dotenv(dotenv_path=path, override=override)
