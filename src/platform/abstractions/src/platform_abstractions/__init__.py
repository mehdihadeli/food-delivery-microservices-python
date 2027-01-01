"""Framework-free contracts shared by every platform package.

Submodules hold the contracts by concern (domain, events, messages, commands, queries,
caching, persistence, serialization, paging). Import from the submodule that owns the
contract; this package only exposes the version.
"""

__version__ = "0.1.0"
