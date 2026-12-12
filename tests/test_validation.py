# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Client-side parameter validation tests (no HTTP calls made)."""

from unittest.mock import patch
import pytest


@pytest.mark.parametrize(
    "method_name",
    [
        "ServiceHidroSerieVazao",
        "ServiceHidroSerieSedimentos",
        "ServiceHidroSerieResumoDescarga",
        "ServiceHidroSerieQA",
        "ServiceHidroSeriePerfilTransversal",
        "ServiceHidroSerieGranulometria",
        "ServiceHidroSerieCotas",
        "ServiceHidroSerieChuva",
    ],
)
def test_conventional_series_rejects_invalid_filtertype(authenticated_client, method_name):
    """Conventional series endpoints must reject unsupported Tipo Filtro Data values."""
    method = getattr(authenticated_client, method_name)
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        result = method(
            stationid=12345678,
            filtertype="INVALID_FILTER",
            startdate="2025-01-01",
            enddate="2025-01-10",
        )
        assert result is None
        assert authenticated_client.lasthttpresponse is None
        assert "Invalid filter type" in authenticated_client.lasterror
        mock_get.assert_not_called()


def test_hidrosat_series_rejects_invalid_filtertype(authenticated_client):
    """HidroSat series must reject unsupported Tipo Filtro Data values."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        result = authenticated_client.ServiceHidrosatSerieDados(
            stationid="SAT001",
            filtertype="WRONG",
            startdate="2025-01-01",
            enddate="2025-01-10",
        )
        assert result is None
        assert "Invalid filter type" in authenticated_client.lasterror
        mock_get.assert_not_called()


@pytest.mark.parametrize(
    "method_name",
    [
        "ServiceHidroinfoanaSerieTelemetricaDetalhada",
        "ServiceHidroinfoanaSerieTelemetricaAdotada",
    ],
)
def test_telemetric_series_rejects_invalid_filter_and_timerange(authenticated_client, method_name):
    """Telemetric endpoints must validate both filtertype and timerange enums."""
    method = getattr(authenticated_client, method_name)
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        assert method(12345, "BAD_FILTER", "HORA_1") is None
        assert "Invalid filter type" in authenticated_client.lasterror

        assert method(12345, "DATA_LEITURA", "MINUTO_99") is None
        assert "Invalid time range" in authenticated_client.lasterror
        mock_get.assert_not_called()


def test_inventario_estacoes_requires_at_least_one_filter(authenticated_client):
    """ServiceHidroInventarioEstacoes must fail client-side if stationid, state, and basinid are all None."""
    with patch("hidroweb_wrapper.HidroWebWrapper.requests.get") as mock_get:
        result = authenticated_client.ServiceHidroInventarioEstacoes()
        assert result is None
        assert "At least one of stationid, state or basinid" in authenticated_client.lasterror

        result_bad_state = authenticated_client.ServiceHidroInventarioEstacoes(state="ZZ")
        assert result_bad_state is None
        assert "Invalid state abbreviation" in authenticated_client.lasterror
        mock_get.assert_not_called()


        