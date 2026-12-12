# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Unit tests for OAuth authentication, token expiration, disk cache, and error handling."""

import json
from pathlib import Path
from unittest.mock import patch

from hidroweb_wrapper import HidroWebWrapper, HidroWebConsts as hwc
from tests.conftest import make_ana_expiry, make_mock_response


def test_service_oauth_success_and_reuse(monkeypatch, tmp_path, valid_oauth_payload):
    """Verifies ServiceOAuth authenticates once and reuses a valid non-expired token."""
    monkeypatch.chdir(tmp_path)
    client = HidroWebWrapper(id="user1", password="secret", authcache=False)

    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = make_mock_response(200, valid_oauth_payload)

        first = client.ServiceOAuth()
        assert first == (
            "mock-jwt-token",
            "mock-bearer-tokenauth",
            valid_oauth_payload[hwc.JSON_ITEMS][hwc.JSON_ITEMS_EXPIRY],
        )
        assert client.lasthttpresponse == 200
        assert client.lasterror is None
        assert mock_get.call_count == 1

        # Second call should reuse cached in-memory token without hitting HTTP
        second = client.ServiceOAuth()
        assert second == first
        assert mock_get.call_count == 1


def test_token_expiration_margin_triggers_refresh(monkeypatch, tmp_path, valid_oauth_payload):
    """Ensures tokens expiring within AUTH_TOKENMARGIN seconds are treated as expired."""
    monkeypatch.chdir(tmp_path)
    client = HidroWebWrapper(id="user1", password="secret", authcache=False)
    client.token = "old-token"
    client.tokenauth = "old-auth"
    # Expires in 30 seconds (< 60s AUTH_TOKENMARGIN)
    client.tokenexpiry = make_ana_expiry(offset_seconds=30)

    assert client._istokenexpired() is True

    data_payload = {
        hwc.JSON_STATUS: hwc.JSON_STATUS_OK,
        hwc.JSON_CODE: hwc.HTTP_OK,
        hwc.JSON_ITEMS: [{"CodUF": 35, "Sigla": "SP"}],
    }

    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.side_effect = [
            make_mock_response(200, valid_oauth_payload),
            make_mock_response(200, data_payload),
        ]

        result = client.ServiceHidroUF(ufid=35)
        assert result == [{"CodUF": 35, "Sigla": "SP"}]
        assert mock_get.call_count == 2
        assert client.tokenauth == "mock-bearer-tokenauth"


def test_oauth_disk_cache_persistence(monkeypatch, tmp_path, valid_oauth_payload):
    """Tests writing and reloading .oauthcache.json when authcache=True."""
    monkeypatch.chdir(tmp_path)
    cache_file = Path(".oauthcache.json")
    assert not cache_file.exists()

    client1 = HidroWebWrapper(id="user1", password="secret", authcache=True)
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = make_mock_response(200, valid_oauth_payload)
        client1.ServiceOAuth()

    assert cache_file.exists()
    cached_json = json.loads(cache_file.read_text(encoding="utf-8"))
    assert cached_json["tokenauth"] == "mock-bearer-tokenauth"

    # Second instance with authcache=True should load from disk and avoid OAuth HTTP call
    client2 = HidroWebWrapper(id="user1", password="secret", authcache=True)
    assert client2.tokenauth == "mock-bearer-tokenauth"
    assert client2._istokenexpired() is False


def test_http_error_and_invalid_json_handling(authenticated_client):
    """Ensures HTTP failures and malformed JSON responses return None and populate lasterror."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = make_mock_response(500, text="Internal Server Error")
        assert authenticated_client.ServiceHidroUF() is None
        assert authenticated_client.lasthttpresponse == 500
        assert "HTTP Error 500" in authenticated_client.lasterror

    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = make_mock_response(200, {"unexpected": "schema"})
        assert authenticated_client.ServiceHidroUF() is None
        assert authenticated_client.lasthttpresponse == 200
        assert "Invalid response structure" in authenticated_client.lasterror


def test_dict_items_normalized_to_list(authenticated_client):
    """Verifies that a single dict in JSON 'items' (e.g., OAUthPermissoes) is wrapped in a list."""
    payload = {
        hwc.JSON_STATUS: hwc.JSON_STATUS_OK,
        hwc.JSON_CODE: hwc.HTTP_OK,
        hwc.JSON_ITEMS: {"permissao": "LEITURA"},
    }
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = make_mock_response(200, payload)
        res = authenticated_client.ServiceOAuthPermissoes("sso-token", "client-123")
        assert res == [{"permissao": "LEITURA"}]

        