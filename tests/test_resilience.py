# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Unit tests for bug fixes and resilience features in HidroWebWrapper."""

from unittest.mock import patch
import pytest

from hidroweb_wrapper import HidroWebConsts as hwc
from tests.conftest import make_mock_response


def _ok_data_response(items=None):
    return make_mock_response(
        200,
        {
            hwc.JSON_STATUS: hwc.JSON_STATUS_OK,
            hwc.JSON_CODE: hwc.HTTP_OK,
            hwc.JSON_ITEMS: items if items is not None else [{"ok": True}],
        },
    )


def test_validation_error_clears_stale_lasthttpresponse(authenticated_client):
    """Client-side validation errors must reset lasthttpresponse to None."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = _ok_data_response()
        assert authenticated_client.ServiceHidroUF(ufid=35) == [{"ok": True}]
        assert authenticated_client.lasthttpresponse == 200

        assert authenticated_client.ServiceHidroSerieChuva(
            12345, "INVALID", "2025-01-01", "2025-01-10"
        ) is None
        assert authenticated_client.lasthttpresponse is None

        mock_get.return_value = _ok_data_response()
        assert authenticated_client.ServiceHidroUF(ufid=35) == [{"ok": True}]
        assert authenticated_client.lasthttpresponse == 200

        assert authenticated_client.ServiceHidroInventarioEstacoes(state="ZZ") is None
        assert authenticated_client.lasthttpresponse is None
        assert "Invalid state abbreviation" in authenticated_client.lasterror


@pytest.mark.parametrize(
    "code,status",
    [
        (401, hwc.JSON_STATUS_OK),
        (200, "ERROR"),
        (500, "FAIL"),
    ],
)
def test_service_oauth_rejects_partial_error_payload(
    authenticated_client, code, status
):
    """ServiceOAuth must fail if either JSON code != 200 OR status != 'OK'."""
    authenticated_client.token = None
    authenticated_client.tokenauth = None
    authenticated_client.tokenexpiry = None

    bad_payload = {
        hwc.JSON_CODE: code,
        hwc.JSON_STATUS: status,
        hwc.JSON_MESSAGE: "Credenciais inválidas",
        hwc.JSON_ITEMS: {},
    }
    with patch(
        "hidroweb_wrapper.HidroWebWrapper.requests.get",
        return_value=make_mock_response(200, bad_payload),
    ):
        assert authenticated_client.ServiceOAuth() is None
        assert "Cannot authenticate: Credenciais inválidas" in authenticated_client.lasterror


def test_http_401_refreshes_token_and_retries_once(
    authenticated_client, valid_oauth_payload
):
    """On HTTP 401, wrapper clears token, refreshes via OAuth, and retries once."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.side_effect = [
            make_mock_response(401, text="Token revoked"),
            make_mock_response(200, valid_oauth_payload),
            _ok_data_response([{"CodUF": 35}]),
        ]

        res = authenticated_client.ServiceHidroUF(ufid=35)
        assert res == [{"CodUF": 35}]
        assert mock_get.call_count == 3
        assert authenticated_client.tokenauth == "mock-bearer-tokenauth"
        assert authenticated_client.lasthttpresponse == 200
        assert authenticated_client.lasterror is None


def test_http_401_does_not_loop_if_retry_also_returns_401(
    authenticated_client, valid_oauth_payload
):
    """Wrapper must stop after a single retry if the refreshed token also gets 401."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.side_effect = [
            make_mock_response(401, text="Old token rejected"),
            make_mock_response(200, valid_oauth_payload),
            make_mock_response(401, text="Still unauthorized"),
        ]

        assert authenticated_client.ServiceHidroUF(ufid=35) is None
        assert mock_get.call_count == 3
        assert authenticated_client.lasthttpresponse == 401
        assert "Still unauthorized" in authenticated_client.lasterror


def test_http_401_reports_oauth_refresh_failure(authenticated_client):
    """If token refresh fails after HTTP 401, lasterror explains both."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.side_effect = [
            make_mock_response(401, text="Unauthorized"),
            make_mock_response(503, text="OAuth unavailable"),
        ]

        assert authenticated_client.ServiceHidroUF(ufid=35) is None
        assert mock_get.call_count == 2
        assert authenticated_client.lasthttpresponse == 503
        assert "Unauthorized (401) and failed to refresh token" in authenticated_client.lasterror


def test_gethidrowebitems_does_not_mutate_caller_headers(authenticated_client):
    """Passing a headers dict to _gethidrowebitems must not mutate it."""
    caller_headers = {"X-Custom": "123"}
    with patch(
        "hidroweb_wrapper.HidroWebWrapper.requests.get",
        return_value=_ok_data_response(),
    ) as mock_get:
        authenticated_client._gethidrowebitems(
            url=f"{hwc.URL_BASE}{hwc.SERVICE_HIDROUF}",
            headers=caller_headers,
        )

    assert caller_headers == {"X-Custom": "123"}
    assert "Authorization" not in caller_headers
    assert mock_get.call_args[1]["headers"]["Authorization"] == "Bearer preloaded-tokenauth"
    assert mock_get.call_args[1]["headers"]["X-Custom"] == "123"


@pytest.mark.parametrize(
    "startdate,enddate,starttime,endtime,expected_msg",
    [
        ("2025-13-01", "2025-13-10", None, None, "Invalid month"),
        ("2025-02-29", "2025-03-01", None, None, "Invalid day"),
        ("2025/01/01", "2025-01-10", None, None, "Invalid date format"),
        ("2025-02-10", "2025-02-01", None, None, "must not be after enddate"),
        ("2025-01-01", "2026-01-02", None, None, "maximum of 366 days"),
        ("2025-01-01", "2025-01-01", "25:00:00", "23:59:59", "Invalid time value"),
        ("2025-01-01", "2025-01-01", "00:00", "23:59:59", "Invalid time format"),
        ("2025-01-01", "2025-01-01", "18:00:00", "08:00:00", "must not be after endtime"),
    ],
)
def test_series_date_and_time_validation(
    authenticated_client, startdate, enddate, starttime, endtime, expected_msg
):
    """Conventional/HidroSat/CurvaDescarga reject invalid dates, times, and spans > 366 days."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        res = authenticated_client.ServiceHidroSerieChuva(
            12345, "DATA_LEITURA", startdate, enddate, starttime, endtime
        )
        assert res is None
        assert authenticated_client.lasthttpresponse is None
        assert expected_msg in authenticated_client.lasterror
        mock_get.assert_not_called()


def test_leap_year_and_366_day_inclusive_boundary_allowed(authenticated_client):
    """2024-01-01..2024-12-31 (366 days inclusive in leap year) and Feb 29 2024 are accepted."""
    with patch(
        "hidroweb_wrapper.HidroWebWrapper.requests.get",
        return_value=_ok_data_response(),
    ) as mock_get:
        assert authenticated_client.ServiceHidroSerieCurvaDescarga(
            12345, "2024-01-01", "2024-12-31"
        ) == [{"ok": True}]
        assert authenticated_client.ServiceHidrosatSerieDados(
            "SAT1", "DATA_LEITURA", "2024-02-29", "2024-03-01"
        ) == [{"ok": True}]
        assert mock_get.call_count == 2


def test_telemetric_and_catalog_date_validation(authenticated_client):
    """Telemetric searchdate and catalog update dates are validated before HTTP calls."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        assert authenticated_client.ServiceHidroinfoanaSerieTelemetricaAdotada(
            12345, "DATA_LEITURA", "HORA_1", searchdate="2025-02-30"
        ) is None
        assert "Invalid day" in authenticated_client.lasterror

        assert authenticated_client.ServiceHidroUF(
            startdate="2025-06-01", enddate="2025-05-01"
        ) is None
        assert "must not be after enddate" in authenticated_client.lasterror

        assert authenticated_client.ServiceHidroInventarioEstacoes(
            state="SP", startdate="bad-date"
        ) is None
        assert "Invalid date format" in authenticated_client.lasterror
        mock_get.assert_not_called()
