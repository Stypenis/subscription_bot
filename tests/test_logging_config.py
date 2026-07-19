"""Regression test for the missing-INFO-log-output fix (quick task
260719-ngg): proves that importing app.main configures the root logger so an
app-owned logger's INFO records are no longer silently dropped.

tests/conftest.py sets the required env vars before any `app.*` import, so
`import app.main` here is safe. Structural assertions only (root logger has
a handler; app.scheduler's effective level is <= INFO) rather than capturing
formatted output, since pytest's own logging plugin manipulates
handlers/levels during capture -- an output-capture assertion would be
brittle. uvicorn's own loggers are out of scope for this additive fix and
are not asserted on here.
"""
import logging

import app.main  # noqa: F401 -- import side effect (logging.basicConfig) is what's under test


def test_app_main_import_configures_root_logger_for_info_level():
    assert logging.getLogger().handlers, "root logger should have a handler after app.main import"
    assert logging.getLogger("app.scheduler").getEffectiveLevel() <= logging.INFO
