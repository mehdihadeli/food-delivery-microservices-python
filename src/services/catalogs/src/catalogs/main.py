"""ASGI application factory entry point."""

from catalogs.app import create_app

__all__ = ["create_app"]
