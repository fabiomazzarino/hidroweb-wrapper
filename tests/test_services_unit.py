# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Parametrized unit tests verifying URLs, query parameters, and headers for all API services."""

from unittest.mock import patch
import pytest

from hidroweb_wrapper import HidroWebConsts as hwc
from tests.conftest import make_mock_response


def _success_response():
    return make_mock_response(
        200,
        {
            hwc.JSON_STATUS: hwc.JSON_STATUS_OK,
            hwc.JSON_CODE: hwc.HTTP_OK,
            hwc.JSON_ITEMS: [{"ok": True}],
        },
    )


def _get_called_url(mock_get) -> str:
    """Extracts the URL whether requests.get was called positionally or via keyword."""
    args, kwargs = mock_get.call_args
    return args[0] if args else kwargs["url"]


@pytest.mark.parametrize(
    "method_name,endpoint",
    [
        ("ServiceHidroSerieVazao", hwc.SERVICE_HIDROSERIEVAZAO),
        ("ServiceHidroSerieSedimentos", hwc.SERVICE_HIDROSERIESEDIMENTOS),
        ("ServiceHidroSerieResumoDescarga", hwc.SERVICE_HIDROSERIERESUMODESCARGA),
        ("ServiceHidroSerieQA", hwc.SERVICE_HIDROSERIEQA),
        ("ServiceHidroSeriePerfilTransversal", hwc.SERVICE_HIDROSERIEPERFILTRANSVERSAL),
        ("ServiceHidroSerieGranulometria", hwc.SERVICE_HIDROSERIEGRANULOMETRIA),
        ("ServiceHidroSerieCotas", hwc.SERVICE_HIDROSERIECOTAS),
        ("ServiceHidroSerieChuva", hwc.SERVICE_HIDROSERIECHUVA),
    ],
)
def test_conventional_series_endpoints_and_params(authenticated_client, method_name, endpoint):
    """Verifies endpoint URLs and Portuguese query parameters for all 8 conventional series."""
    method = getattr(authenticated_client, method_name)
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = _success_response()

        res = method(
            stationid=62650000,
            filtertype="DATA_LEITURA",
            startdate="2025-01-01",
            enddate="2025-01-31",
            starttime="00:00:00",
            endtime="23:59:59",
        )
        assert res == [{"ok": True}]

        _, kwargs = mock_get.call_args
        assert _get_called_url(mock_get) == f"{hwc.URL_BASE}{endpoint}"
        assert kwargs["params"] == {
            "Código da Estação": 62650000,
            "Tipo Filtro Data": "DATA_LEITURA",
            "Data Inicial (yyyy-MM-dd)": "2025-01-01",
            "Data Final (yyyy-MM-dd)": "2025-01-31",
            "Horário Inicial (00:00:00)": "00:00:00",
            "Horário Final (23:59:59)": "23:59:59",
        }
        assert kwargs["headers"]["Authorization"] == "Bearer preloaded-tokenauth"


def test_curva_descarga_omits_filtertype(authenticated_client):
    """Verifies ServiceHidroSerieCurvaDescarga sends no Tipo Filtro Data parameter."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = _success_response()

        res = authenticated_client.ServiceHidroSerieCurvaDescarga(
            stationid=62650000,
            startdate="2025-01-01",
            enddate="2025-06-30",
        )
        assert res == [{"ok": True}]

        _, kwargs = mock_get.call_args
        assert _get_called_url(mock_get) == f"{hwc.URL_BASE}{hwc.SERVICE_HIDROSERIECURVADESCARGA}"
        assert kwargs["params"] == {
            "Código da Estação": 62650000,
            "Data Inicial (yyyy-MM-dd)": "2025-01-01",
            "Data Final (yyyy-MM-dd)": "2025-06-30",
        }
        assert "Tipo Filtro Data" not in kwargs["params"]


@pytest.mark.parametrize(
    "method_name,endpoint",
    [
        ("ServiceHidroinfoanaSerieTelemetricaDetalhada", hwc.SERVICE_HIDROINFOANASERIETELEMETRIADETALHADA),
        ("ServiceHidroinfoanaSerieTelemetricaAdotada", hwc.SERVICE_HIDROINFOANASERIETELEMETRIAADOTADA),
    ],
)
def test_telemetric_series_endpoints_and_params(authenticated_client, method_name, endpoint):
    """Verifies endpoint URLs and query parameters for detailed and adopted telemetric series."""
    method = getattr(authenticated_client, method_name)
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = _success_response()

        res = method(
            stationid=62650000,
            filtertype="DATA_ULTIMA_ATUALIZACAO",
            timerange="HORA_24",
            searchdate="2025-02-15",
        )
        assert res == [{"ok": True}]

        _, kwargs = mock_get.call_args
        assert _get_called_url(mock_get) == f"{hwc.URL_BASE}{endpoint}"
        assert kwargs["params"] == {
            "Código da Estação": 62650000,
            "Tipo Filtro Data": "DATA_ULTIMA_ATUALIZACAO",
            "Range Intervalo de busca": "HORA_24",
            "Data de Busca (yyyy-MM-dd)": "2025-02-15",
        }


def test_hidrosat_endpoints_and_params(authenticated_client):
    """Verifies both HidroSat endpoints and string stationid handling."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = _success_response()
        authenticated_client.ServiceHidrosatSerieDados(
            stationid="VS_001",
            filtertype="DATA_LEITURA",
            startdate="2025-01-01",
            enddate="2025-02-01",
        )
        _, kwargs = mock_get.call_args
        assert _get_called_url(mock_get) == f"{hwc.URL_BASE}{hwc.SERVICE_HIDROSATSERIEDADOS}"
        assert kwargs["params"]["Código da Estação"] == "VS_001"

    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = _success_response()
        authenticated_client.ServiceHidrosatInventarioEstacoes(stationid="VS_001")
        _, kwargs = mock_get.call_args
        assert _get_called_url(mock_get) == f"{hwc.URL_BASE}{hwc.SERVICE_HIDROSATINVENTARIOESTACOES}"
        assert kwargs["params"] == {"Código da Estação": "VS_001"}


@pytest.mark.parametrize(
    "method_name,endpoint,call_kwargs,expected_id_param,expected_id_val",
    [
        ("ServiceHidroUF", hwc.SERVICE_HIDROUF, {"ufid": 35}, "Código da UF", 35),
        ("ServiceHidroSubBacia", hwc.SERVICE_HIDROSUBBACIA, {"subbasinid": 62}, "Código da Sub-Bacia", 62),
        ("ServiceHidroRio", hwc.SERVICE_HIDRORIO, {"riverid": 100}, "Código do Rio", 100),
        ("ServiceHidroMunicipio", hwc.SERVICE_HIDROMUNICIPIO, {"cityid": 500}, "Código do Município", 500),
        ("ServiceHidroEntidade", hwc.SERVICE_HIDROENTIDADE, {"entityid": 10}, "Código da Entidade", 10),
        ("ServiceHidroBacia", hwc.SERVICE_HIDROBACIA, {"basinid": 6}, "Código da Bacia", 6),
    ],
)
def test_catalog_endpoints_and_params(
    authenticated_client, method_name, endpoint, call_kwargs, expected_id_param, expected_id_val
):
    """Verifies URLs and optional filter parameters for all catalog endpoints."""
    method = getattr(authenticated_client, method_name)
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = _success_response()

        res = method(**call_kwargs, startdate="2025-01-01", enddate="2025-12-31")
        assert res == [{"ok": True}]

        _, kwargs = mock_get.call_args
        assert _get_called_url(mock_get) == f"{hwc.URL_BASE}{endpoint}"
        assert kwargs["params"] == {
            expected_id_param: expected_id_val,
            "Data Atualização Inicial (yyyy-MM-dd)": "2025-01-01",
            "Data Atualização Final (yyyy-MM-dd)": "2025-12-31",
        }


def test_inventario_estacoes_params(authenticated_client):
    """Verifies ServiceHidroInventarioEstacoes sends combined filters properly."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = _success_response()

        res = authenticated_client.ServiceHidroInventarioEstacoes(
            stationid=62650000,
            state="SP",
            basinid=6,
            startdate="2025-01-01",
            enddate="2025-06-01",
        )
        assert res == [{"ok": True}]

        _, kwargs = mock_get.call_args
        assert _get_called_url(mock_get) == f"{hwc.URL_BASE}{hwc.SERVICE_HIDROINVENTARIOESTACOES}"
        assert kwargs["params"] == {
            "Código da Estação": 62650000,
            "Unidade Federativa": "SP",
            "Código da Bacia": 6,
            "Data Atualização Inicial (yyyy-MM-dd)": "2025-01-01",
            "Data Atualização Final (yyyy-MM-dd)": "2025-06-01",
        }


def test_oauth_permissoes_headers(authenticated_client):
    """Verifies ServiceOAuthPermissoes passes accesstoken and clientid in HTTP headers."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        mock_get.return_value = _success_response()

        res = authenticated_client.ServiceOAuthPermissoes(
            accesstoken="my-sso-token",
            clientid="my-client-id",
        )
        assert res == [{"ok": True}]

        _, kwargs = mock_get.call_args
        assert _get_called_url(mock_get) == f"{hwc.URL_BASE}{hwc.SERVICE_OAUTHPERMISSOES}"
        assert kwargs["headers"]["accesstoken"] == "my-sso-token"
        assert kwargs["headers"]["clientid"] == "my-client-id"
        assert kwargs["headers"]["Authorization"] == "Bearer preloaded-tokenauth"