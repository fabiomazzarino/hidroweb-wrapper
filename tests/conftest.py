# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Shared pytest fixtures for testing HidroWebWrapper."""

from datetime import datetime, timedelta, timezone
import importlib
from unittest.mock import MagicMock, patch
import pytest

from hidroweb_wrapper import HidroWebWrapper, HidroWebConsts as hwc

_hw_mod = importlib.import_module("hidroweb_wrapper.HidroWebWrapper")


def patch_requests_get(**kwargs):
    """Patches ``requests.get`` on the HidroWebWrapper module (Python 3.10+ safe).

    Avoids ``patch('hidroweb_wrapper.HidroWebWrapper.requests.get')``, which fails
    on Python 3.10 because ``hidroweb_wrapper.__init__`` re-exports the class
    ``HidroWebWrapper`` under the same name as its submodule.
    """
    return patch.object(_hw_mod.requests, "get", **kwargs)


def make_ana_expiry(offset_seconds: int = 3600) -> str:
    """Builds a timestamp string matching the ANA OAuth 'validade' format."""
    target = datetime.now(timezone.utc) + timedelta(seconds=offset_seconds)
    formatted = target.strftime("%a %b %d %H:%M:%S GMT%z %Y")
    # Insert colon in timezone offset (e.g., GMT+0000 -> GMT+00:00)
    return formatted[:-7] + ":" + formatted[-7:]


def make_mock_response(status_code: int = 200, json_payload: dict | None = None, text: str = "") -> MagicMock:
    """Creates a mock ``requests.Response`` object."""
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text
    resp.json.return_value = json_payload if json_payload is not None else {}
    return resp


@pytest.fixture
def valid_oauth_payload() -> dict:
    """Returns a valid ANA OAuth JSON payload with a 1-hour expiry."""
    return {
        hwc.JSON_STATUS: hwc.JSON_STATUS_OK,
        hwc.JSON_CODE: hwc.HTTP_OK,
        hwc.JSON_MESSAGE: "Sucesso",
        hwc.JSON_ITEMS: {
            hwc.JSON_ITEMS_TOKEN: "mock-jwt-token",
            hwc.JSON_ITEMS_TOKENAUTH: "mock-bearer-tokenauth",
            hwc.JSON_ITEMS_EXPIRY: make_ana_expiry(offset_seconds=3600),
        },
    }


@pytest.fixture
def authenticated_client(monkeypatch, tmp_path) -> HidroWebWrapper:
    """Returns a HidroWebWrapper instance pre-loaded with a valid non-expired token."""
    monkeypatch.chdir(tmp_path)
    client = HidroWebWrapper(id="test_user", password="test_password", authcache=False)
    client.token = "preloaded-token"
    client.tokenauth = "preloaded-tokenauth"
    client.tokenexpiry = make_ana_expiry(offset_seconds=3600)
    return client
