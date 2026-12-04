import asyncio
import sys
import types

import pytest

from utils.browser_utils import get_camoufox_headless, open_camoufox


class RestrictiveConstraints(Exception):
    pass


def test_get_camoufox_headless_explicit_values(monkeypatch):
    monkeypatch.setenv("CAMOUFOX_HEADLESS", "true")
    assert get_camoufox_headless() is True

    monkeypatch.setenv("CAMOUFOX_HEADLESS", "1")
    assert get_camoufox_headless() is True

    monkeypatch.setenv("CAMOUFOX_HEADLESS", "false")
    assert get_camoufox_headless() is False

    monkeypatch.setenv("CAMOUFOX_HEADLESS", "0")
    assert get_camoufox_headless() is False

    monkeypatch.setenv("CAMOUFOX_HEADLESS", "virtual")
    assert get_camoufox_headless() == "virtual"

    monkeypatch.setenv("CAMOUFOX_HEADLESS", "virtual-gpu")
    assert get_camoufox_headless() == "virtual-gpu"


def test_get_camoufox_headless_auto_platform_defaults(monkeypatch):
    monkeypatch.delenv("CAMOUFOX_HEADLESS", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    monkeypatch.setattr(sys, "platform", "linux")
    assert get_camoufox_headless() is True

    monkeypatch.setenv("DISPLAY", ":99")
    assert get_camoufox_headless() is False

    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setattr(sys, "platform", "win32")
    assert get_camoufox_headless() is False


def test_open_camoufox_retries_with_fallback_screen_on_restrictive_constraints(monkeypatch):
    calls = []

    class DummyScreen:
        def __init__(self, max_width=None, max_height=None):
            self.max_width = max_width
            self.max_height = max_height

    class DummyAsyncCamoufox:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.exited = False

        async def __aenter__(self):
            calls.append(dict(self.kwargs))
            if len(calls) == 1:
                raise RestrictiveConstraints(
                    'Cannot generate fingerprint: screen=({"width":1280,"height":720}) is impossible with constraint: os="MacOS"'
                )
            return {"ok": True, "kwargs": self.kwargs}

        async def __aexit__(self, exc_type, exc, tb):
            self.exited = True
            return False

    fake_camoufox = types.ModuleType("camoufox")
    fake_async_api = types.ModuleType("camoufox.async_api")
    fake_async_api.AsyncCamoufox = DummyAsyncCamoufox
    fake_fingerprints = types.ModuleType("camoufox.fingerprints")
    fake_fingerprints.Screen = DummyScreen

    monkeypatch.setitem(sys.modules, "camoufox", fake_camoufox)
    monkeypatch.setitem(sys.modules, "camoufox.async_api", fake_async_api)
    monkeypatch.setitem(sys.modules, "camoufox.fingerprints", fake_fingerprints)
    monkeypatch.setenv("CAMOUFOX_HEADLESS", "false")

    async def _run():
        async with open_camoufox(os="macos", humanize=True) as browser:
            assert browser["ok"] is True

    asyncio.run(_run())

    assert len(calls) == 2
    assert calls[0]["headless"] is False
    assert "screen" not in calls[0]
    assert isinstance(calls[1]["screen"], DummyScreen)
    assert (calls[1]["screen"].max_width, calls[1]["screen"].max_height) == (3840, 2160)


def test_open_camoufox_retries_on_retina_physical_scale_overflow(monkeypatch):
    calls = []

    class DummyScreen:
        def __init__(self, max_width=None, max_height=None):
            self.max_width = max_width
            self.max_height = max_height

    class DummyAsyncCamoufox:
        def __init__(self, **kwargs):
            self.kwargs = kwargs

        async def __aenter__(self):
            calls.append(dict(self.kwargs))
            if len(calls) == 1:
                raise ValueError(
                    "window.outerWidth 1440 at display scale 2 needs 2880 pixels, but this monitor has 1920. Pass a smaller screen and window, or run headless."
                )
            return {"ok": True}

        async def __aexit__(self, exc_type, exc, tb):
            return False

    fake_camoufox = types.ModuleType("camoufox")
    fake_async_api = types.ModuleType("camoufox.async_api")
    fake_async_api.AsyncCamoufox = DummyAsyncCamoufox
    fake_fingerprints = types.ModuleType("camoufox.fingerprints")
    fake_fingerprints.Screen = DummyScreen

    monkeypatch.setitem(sys.modules, "camoufox", fake_camoufox)
    monkeypatch.setitem(sys.modules, "camoufox.async_api", fake_async_api)
    monkeypatch.setitem(sys.modules, "camoufox.fingerprints", fake_fingerprints)
    monkeypatch.setenv("CAMOUFOX_HEADLESS", "false")

    async def _run():
        async with open_camoufox(os="macos") as browser:
            assert browser["ok"] is True

    asyncio.run(_run())
    assert len(calls) == 2
    assert (calls[1]["screen"].max_width, calls[1]["screen"].max_height) == (3840, 2160)


def test_open_camoufox_does_not_retry_body_exceptions(monkeypatch):
    calls = []

    class DummyAsyncCamoufox:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.exited = False

        async def __aenter__(self):
            calls.append(dict(self.kwargs))
            return self

        async def __aexit__(self, exc_type, exc, tb):
            self.exited = True
            return False

    fake_camoufox = types.ModuleType("camoufox")
    fake_async_api = types.ModuleType("camoufox.async_api")
    fake_async_api.AsyncCamoufox = DummyAsyncCamoufox

    monkeypatch.setitem(sys.modules, "camoufox", fake_camoufox)
    monkeypatch.setitem(sys.modules, "camoufox.async_api", fake_async_api)
    monkeypatch.setenv("CAMOUFOX_HEADLESS", "true")

    cm_ref = None

    async def _run():
        nonlocal cm_ref
        async with open_camoufox(os="macos") as browser:
            cm_ref = browser
            raise RuntimeError("page failed")

    with pytest.raises(RuntimeError, match="page failed"):
        asyncio.run(_run())

    assert len(calls) == 1
    assert calls[0]["headless"] is True
    assert cm_ref is not None and cm_ref.exited is True
