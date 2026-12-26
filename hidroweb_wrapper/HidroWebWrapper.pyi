# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Type stubs for ``HidroWebWrapper`` (CPython tooling without impacting MicroPython)."""

from typing import Any

_IS_MICROPYTHON: bool
_MAX_SERIES_DAYS: int
gc: Any
json: Any
requests: Any

def _days_from_civil(year: int, month: int, day: int) -> int: ...
def _parse_iso_date(date_str: str) -> int: ...
def _parse_iso_time(time_str: str) -> int: ...
def _utc_tuple_to_seconds(
    year: int, month: int, day: int, hour: int, minute: int, second: int
) -> int: ...
def _parse_ana_timestamp(timestamp: str) -> int: ...
def _urlquote(value: Any) -> str: ...
def _build_url(url: str, params: dict[str, Any] | None) -> str: ...

class HidroWebWrapper:
    id: str
    password: str
    token: str | None
    tokenauth: str | None
    tokenexpiry: str | None
    authcache: bool
    lasthttpresponse: int | None
    lasterror: str | None

    def __init__(self, id: str, password: str, authcache: bool = False) -> None: ...
    def _saveoauthcache(self) -> None: ...
    def _loadoauthcache(self) -> tuple[str | None, str | None, str | None] | None: ...
    def _istokenexpired(self) -> bool: ...
    def _httpget(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None: ...
    def _set_validation_error(self, message: str) -> None: ...
    def _validate_date_range(
        self,
        startdate: str | None,
        enddate: str | None,
        starttime: str | None = None,
        endtime: str | None = None,
        max_days: int | None = None,
    ) -> bool: ...
    def _gethidrowebitems(
        self,
        url: str,
        headers: dict[str, str] | None = None,
        params: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def SetCredentials(self, id: str, password: str) -> None: ...
    def ServiceOAuthPermissoes(
        self, accesstoken: str, clientid: str
    ) -> list[dict[str, Any]] | None: ...
    def ServiceOAuth(self) -> tuple[str, str, str] | None: ...
    def ServiceHidrosatSerieDados(
        self,
        stationid: str,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidrosatInventarioEstacoes(
        self,
        stationid: str | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroinfoanaSerieTelemetricaDetalhada(
        self,
        stationid: int,
        filtertype: str,
        timerange: str,
        searchdate: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroinfoanaSerieTelemetricaAdotada(
        self,
        stationid: int,
        filtertype: str,
        timerange: str,
        searchdate: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroUF(
        self,
        ufid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSubBacia(
        self,
        subbasinid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSerieVazao(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSerieSedimentos(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSerieResumoDescarga(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSerieQA(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSeriePerfilTransversal(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSerieGranulometria(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSerieCurvaDescarga(
        self,
        stationid: int,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSerieCotas(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroSerieChuva(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroRio(
        self,
        riverid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroMunicipio(
        self,
        cityid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroInventarioEstacoes(
        self,
        stationid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
        state: str | None = None,
        basinid: int | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroEntidade(
        self,
        entityid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
    def ServiceHidroBacia(
        self,
        basinid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list[dict[str, Any]] | None: ...
