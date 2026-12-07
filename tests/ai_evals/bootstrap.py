"""Eval-only bootstrap for the eager production ASGI module."""

from contextlib import contextmanager
from importlib import import_module
from logging import NullHandler
import sqlite3
import sys
from pathlib import Path
from unittest.mock import patch


_BOOTSTRAPPED = None


@contextmanager
def owned_sqlite(allowed):
    connect = sqlite3.connect

    def guarded(path, *args, **kwargs):
        if Path(path).resolve() != allowed.resolve():
            raise AssertionError('SQLite access outside the owned evaluation fixture')
        return connect(path, *args, **kwargs)

    with patch.object(sqlite3, 'connect', guarded):
        yield


def app_module(settings):
    global _BOOTSTRAPPED
    existing = sys.modules.get('bdr_assistant.app')
    if existing is not None:
        if existing is not _BOOTSTRAPPED:
            raise RuntimeError('Production app imported before the isolated evaluation bootstrap')
        return existing

    def discard_log(*args, **kwargs):
        return NullHandler()

    with patch('dotenv.load_dotenv', return_value=False), patch(
        'logging.handlers.RotatingFileHandler', discard_log
    ):
        settings_module = import_module('bdr_assistant.settings')
        # Diagnostics initializes its directory on import. Keep that side
        # effect in the fixture, then restore ROOT for the production SQL seed.
        with patch.object(settings_module, 'ROOT', settings.db_path.parent):
            import_module('bdr_assistant.diagnostics')
        with patch.object(settings_module, 'Settings', lambda: settings), patch(
            'bdr_assistant.diagnostics.logger.disabled', True
        ):
            _BOOTSTRAPPED = import_module('bdr_assistant.app')
            return _BOOTSTRAPPED
