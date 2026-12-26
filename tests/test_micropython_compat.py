# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Unit tests verifying MicroPython/ESP-32 compatibility of HidroWebWrapper."""

import ast
from datetime import datetime, timezone
import importlib
import json
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest

from hidroweb_wrapper import HidroWebConsts as hwc
hw_mod = importlib.import_module("hidroweb_wrapper.HidroWebWrapper")
from hidroweb_wrapper.HidroWebWrapper import (
    HidroWebWrapper,
    _build_url,
    _parse_ana_timestamp,
    _urlquote,
)
from tests.conftest import make_ana_expiry, make_mock_response


class _FakeMicroPythonJson:
    """Mimics ujson: rejects CPython-only ensure_ascii and indent kwargs."""

    @staticmethod
    def dumps(obj):
        return json.dumps(obj)

    @staticmethod
    def loads(s):
        return json.loads(s)


def _enable_micropython_mode(monkeypatch):
    """Switches HidroWebWrapper module globals into simulated MicroPython mode."""
    fake_gc = MagicMock()
    monkeypatch.setattr(hw_mod, "_IS_MICROPYTHON", True)
    monkeypatch.setattr(hw_mod, "gc", fake_gc, raising=False)
    monkeypatch.setattr(hw_mod, "json", _FakeMicroPythonJson)
    return fake_gc


def test_urlquote_and_build_url_utf8():
    """Verifies UTF-8 percent-encoding for Portuguese ANA query parameters."""
    assert _urlquote("DATA_LEITURA") == "DATA_LEITURA"
    assert _urlquote("Código da Estação") == "C%C3%B3digo%20da%20Esta%C3%A7%C3%A3o"

    url = _build_url(
        "https://www.ana.gov.br/hidrowebservice/EstacoesTelemetricas/HidroSerieChuva/v1",
        {"Código da Estação": 62650000, "Tipo Filtro Data": "DATA_LEITURA"},
    )
    assert url == (
        "https://www.ana.gov.br/hidrowebservice/EstacoesTelemetricas/HidroSerieChuva/v1"
        "?C%C3%B3digo%20da%20Esta%C3%A7%C3%A3o=62650000"
        "&Tipo%20Filtro%20Data=DATA_LEITURA"
    )
    assert _build_url("https://example.com/a?x=1", {"y": 2}) == "https://example.com/a?x=1&y=2"
    assert _build_url("https://example.com/a", None) == "https://example.com/a"


@pytest.mark.parametrize(
    "raw,expected_dt",
    [
        ("Mon Dec 26 04:01:55 GMT+00:00 2026", datetime(2026, 12, 26, 4, 1, 55, tzinfo=timezone.utc)),
        ("Mon Dec 26 01:01:55 GMT-03:00 2026", datetime(2026, 12, 26, 4, 1, 55, tzinfo=timezone.utc)),
        ("Mon Dec 26 04:01:55 GMT+0000 2026", datetime(2026, 12, 26, 4, 1, 55, tzinfo=timezone.utc)),
        ("Fri Jan 01 00:00:00 UTC 2027", datetime(2027, 1, 1, 0, 0, 0, tzinfo=timezone.utc)),
    ],
)
def test_parse_ana_timestamp_matches_datetime(raw, expected_dt):
    """Ensures pure-UTC timestamp parser matches CPython datetime across offsets."""
    assert _parse_ana_timestamp(raw) == int(expected_dt.timestamp())


def test_istokenexpired_handles_invalid_timestamp(authenticated_client):
    """Malformed expiry timestamps must safely trigger token refresh."""
    authenticated_client.tokenexpiry = "not-a-valid-timestamp"
    assert authenticated_client._istokenexpired() is True


def test_micropython_get_encodes_params_closes_socket_and_collects_gc(
    monkeypatch, tmp_path
):
    """In MicroPython mode, params are appended to URL, resp.close() and gc.collect() run."""
    monkeypatch.chdir(tmp_path)
    fake_gc = _enable_micropython_mode(monkeypatch)

    client = HidroWebWrapper(id="u", password="p", authcache=False)
    client.token = "t"
    client.tokenauth = "ta"
    client.tokenexpiry = make_ana_expiry(offset_seconds=3600)

    mock_resp = make_mock_response(
        200,
        {
            hwc.JSON_STATUS: hwc.JSON_STATUS_OK,
            hwc.JSON_CODE: hwc.HTTP_OK,
            hwc.JSON_ITEMS: [{"CodUF": 35}],
        },
    )

    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get", return_value=mock_resp) as mock_get:
        res = client.ServiceHidroUF(ufid=35)

    assert res == [{"CodUF": 35}]
    args, kwargs = mock_get.call_args
    assert "params" not in kwargs
    assert "C%C3%B3digo%20da%20UF=35" in args[0]
    assert kwargs["headers"]["Authorization"] == "Bearer ta"
    assert kwargs["timeout"] == hwc.HTTP_TIMEOUT
    mock_resp.close.assert_called_once()
    fake_gc.collect.assert_called_once()


def test_micropython_timeout_typeerror_fallback(monkeypatch, tmp_path):
    """Older urequests builds without timeout= must fall back cleanly."""
    monkeypatch.chdir(tmp_path)
    fake_gc = _enable_micropython_mode(monkeypatch)

    client = HidroWebWrapper(id="u", password="p", authcache=False)
    client.token = "t"
    client.tokenauth = "ta"
    client.tokenexpiry = make_ana_expiry(offset_seconds=3600)

    mock_resp = make_mock_response(
        200,
        {
            hwc.JSON_STATUS: hwc.JSON_STATUS_OK,
            hwc.JSON_CODE: hwc.HTTP_OK,
            hwc.JSON_ITEMS: [{"ok": True}],
        },
    )

    def legacy_get(url, headers=None, **kwargs):
        if "timeout" in kwargs:
            raise TypeError("unexpected keyword argument 'timeout'")
        return mock_resp

    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get", side_effect=legacy_get) as mock_get:
        res = client.ServiceHidroUF()

    assert res == [{"ok": True}]
    assert mock_get.call_count == 2
    mock_resp.close.assert_called_once()
    fake_gc.collect.assert_called_once()


def test_micropython_oauth_cache_and_corrupted_file(
    monkeypatch, tmp_path, valid_oauth_payload
):
    """Tests ujson-compatible cache write/read and recovery from corrupted JSON."""
    monkeypatch.chdir(tmp_path)
    _enable_micropython_mode(monkeypatch)

    mock_resp = make_mock_response(200, valid_oauth_payload)
    client = HidroWebWrapper(id="u", password="p", authcache=True)
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get", return_value=mock_resp):
        result = client.ServiceOAuth()

    assert result is not None
    mock_resp.close.assert_called_once()

    reloaded = HidroWebWrapper(id="u", password="p", authcache=True)
    assert reloaded.tokenauth == "mock-bearer-tokenauth"

    Path(".oauthcache.json").write_text("{broken json", encoding="utf-8")
    recovered = HidroWebWrapper(id="u", password="p", authcache=True)
    assert recovered.token is None
    assert recovered.tokenauth is None


def test_httpget_handles_oserror_and_invalid_json_and_closes_resp(monkeypatch, tmp_path):
    """Ensures OSError and ValueError from resp.json() are handled and resp.close() is called."""
    monkeypatch.chdir(tmp_path)
    _enable_micropython_mode(monkeypatch)

    client = HidroWebWrapper(id="u", password="p", authcache=False)
    client.token = "t"
    client.tokenauth = "ta"
    client.tokenexpiry = make_ana_expiry(offset_seconds=3600)

    with patch(
        "hidroweb_wrapper.HidroWebWrapper.requests.get",
        side_effect=OSError("WiFi disconnected"),
    ):
        assert client.ServiceHidroUF() is None
        assert client.lasthttpresponse is None
        assert "Request error" in client.lasterror

    bad_json_resp = make_mock_response(200)
    bad_json_resp.json.side_effect = ValueError("syntax error in JSON")
    with patch(
        "hidroweb_wrapper.HidroWebWrapper.requests.get",
        return_value=bad_json_resp,
    ):
        assert client.ServiceHidroUF() is None
        assert client.lasthttpresponse == 200
        assert "Invalid JSON response" in client.lasterror
        bad_json_resp.close.assert_called_once()


def test_no_cpython_only_imports_or_union_annotations():
    """Guards against reintroducing datetime/pathlib/re imports or PEP 604 '|' annotations."""
    source_path = Path(hw_mod.__file__)
    tree = ast.parse(source_path.read_text(encoding="utf-8"))

    forbidden_modules = {"datetime", "pathlib", "re"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                assert alias.name.split(".")[0] not in forbidden_modules
        elif isinstance(node, ast.ImportFrom) and node.module:
            assert node.module.split(".")[0] not in forbidden_modules
        elif isinstance(node, ast.FunctionDef):
            annotations = [node.returns] if node.returns else []
            for arg in node.args.args + node.args.kwonlyargs:
                if arg.annotation is not None:
                    annotations.append(arg.annotation)
            for ann in annotations:
                for sub in ast.walk(ann):
                    assert not isinstance(sub, ast.BitOr), (
                        f"PEP 604 union annotation found in {node.name} (incompatible with MicroPython)"
                    )
