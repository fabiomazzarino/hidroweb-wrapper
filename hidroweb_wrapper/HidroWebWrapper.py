# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Synchronous wrapper for accessing the ANA HidroWeb API.

This module provides the :class:`HidroWebWrapper` class to handle OAuth
authentication, local token caching, and data retrieval across all 21
endpoints of the Brazilian National Water and Sanitation Agency (ANA)
HidroWeb REST API.
"""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import requests

from .HidroWebConsts import HidroWebConsts as hwc


class HidroWebWrapper:
    """Synchronous client wrapper for the ANA HidroWeb REST API.

    Manages OAuth token lifecycle, optional disk caching for authentication
    tokens, and standardized GET requests across HidroWeb telemetry,
    conventional series, satellite series, and catalog services.
    """

    def __init__(self, id: str, password: str, authcache: bool = False):
        """Initializes the HidroWebWrapper instance with user credentials.

        :param id: ANA HidroWeb user identifier (Identificador).
        :param password: ANA HidroWeb user password (Senha).
        :param authcache: If True, loads and persists the OAuth token to a local
            cache file (``.oauthcache.json``). Defaults to False.
        """
        self.SetCredentials(id, password)

        self.token: str | None = None
        self.tokenauth: str | None = None
        self.tokenexpiry: str | None = None

        self.authcache = authcache
        self._loadoauthcache()

        self.lasthttpresponse: int | None = None
        self.lasterror: str | None = None

    def _saveoauthcache(self):
        """Saves the current OAuth token, authentication token, and expiry to disk.

        Writes the payload as UTF-8 JSON to ``.oauthcache.json`` when
        ``authcache`` is enabled.
        """
        if not self.authcache:
            return

        filename = '.oauthcache.json'
        cache = Path(filename)
        payload = {
            'token': self.token,
            'tokenauth': self.tokenauth,
            'tokenexpiry': self.tokenexpiry,
        }
        cache.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding='utf-8',
        )

    def _loadoauthcache(self) -> tuple | None:
        """Loads cached OAuth credentials from ``.oauthcache.json`` if enabled and present.

        :return: A 3-element tuple ``(token, tokenauth, tokenexpiry)`` if cache
            loading succeeds, or ``None`` if disabled or the cache file does not
            exist.
        """
        if not self.authcache:
            return None

        filename = '.oauthcache.json'
        cache = Path(filename)

        if not cache.exists():
            return None

        payload = json.loads(cache.read_text(encoding='utf-8'))
        self.token = payload.get('token', None)
        self.tokenauth = payload.get('tokenauth', None)
        self.tokenexpiry = payload.get('tokenexpiry', None)

        return (self.token, self.tokenauth, self.tokenexpiry)

    def _istokenexpired(self) -> bool:
        """Checks whether the current OAuth token is missing or near expiration.

        Applies a safety buffer defined by ``hwc.AUTH_TOKENMARGIN`` seconds before
        the actual expiration timestamp.

        :return: ``True`` if the token is missing or expired (a new token is
            needed), ``False`` otherwise.
        """
        if self.token is None or self.tokenauth is None or self.tokenexpiry is None:
            return True

        timestamp = re.sub(
            r'GMT([+-]\d{2}):(\d{2})', r'\1\2', self.tokenexpiry
        ).strip()
        tsexpriry = datetime.strptime(timestamp, '%a %b %d %H:%M:%S %z %Y')
        tsnow = datetime.now(timezone.utc)

        return tsnow >= (
            tsexpriry - timedelta(seconds=hwc.AUTH_TOKENMARGIN)
        )

    def _gethidrowebitems(
        self, url: str, headers: dict | None = None, params: dict | None = None
    ) -> list | None:
        """Performs an authenticated GET request to a HidroWeb API endpoint.

        Automatically refreshes the OAuth bearer token if it has expired before
        issuing the request. Updates ``lasthttpresponse`` and ``lasterror`` on
        failure.

        :param url: Target endpoint URL.
        :param headers: Optional HTTP headers dictionary to merge with
            authorization.
        :param params: Optional query string parameters dictionary.
        :return: List of items from the JSON ``items`` field on success, or
            ``None`` if authentication, HTTP status, or payload validation
            fails.
        """
        if self._istokenexpired() and self.ServiceOAuth() is None:
            self.lasterror = (
                'Token expired and failed to refresh token'
                f'{" - " + self.lasterror if self.lasterror else ""}'
            )
            return None

        if headers is None:
            headers = {}
        headers[hwc.PARAM_AUTHORIZATION] = (
            f'{hwc.PARAM_AUTHORIZATION_BEARER}{self.tokenauth}'
        )

        resp = requests.get(
            url, headers=headers, params=params, timeout=hwc.HTTP_TIMEOUT
        )
        self.lasthttpresponse = resp.status_code
        if resp.status_code != hwc.HTTP_OK:
            self.lasterror = f'HTTP Error {resp.status_code}: {resp.text}'
            return None

        payload = resp.json()
        if (
            hwc.JSON_STATUS not in payload
            or hwc.JSON_CODE not in payload
            or hwc.JSON_ITEMS not in payload
        ):
            self.lasterror = f'Invalid response structure: {payload}'
            return None

        items = payload[hwc.JSON_ITEMS]
        if isinstance(items, dict):
            items = [items]
        elif not isinstance(items, list):
            self.lasterror = f'Invalid items type in response: {payload}'
            return None

        self.lasterror = None
        return items

    def _getconventionalseries(
        self,
        endpoint: str,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Helper method for conventional station time-series endpoints.

        Validates ``filtertype`` and builds standard query parameters shared
        across conventional HidroSerie endpoints.

        :param endpoint: Relative service path from :class:`HidroWebConsts`.
        :param stationid: Conventional monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing time-series records, or
            ``None`` if validation or the request fails.
        """
        if filtertype not in hwc.PARAMVALUE_VALIDFILTERS:
            self.lasterror = f'Invalid filter type: {filtertype}'
            return None

        url = f'{hwc.URL_BASE}{endpoint}'
        params = {
            hwc.PARAM_STATIONID: stationid,
            hwc.PARAM_FILTERTYPE: filtertype,
            hwc.PARAM_STARTDATE: startdate,
            hwc.PARAM_ENDDATE: enddate,
        }
        if starttime is not None:
            params[hwc.PARAM_STARTTIME] = starttime
        if endtime is not None:
            params[hwc.PARAM_ENDTIME] = endtime

        return self._gethidrowebitems(url=url, params=params)

    def _gettelemetricseries(
        self,
        endpoint: str,
        stationid: int,
        filtertype: str,
        timerange: str,
        searchdate: str | None = None,
    ) -> list | None:
        """Helper method for telemetric station time-series endpoints.

        Validates ``filtertype`` and ``timerange`` against allowed enum values
        and issues the GET request.

        :param endpoint: Relative service path from :class:`HidroWebConsts`.
        :param stationid: Telemetric monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param timerange: Search interval enum value (must be in
            ``hwc.PARAMVALUE_TIMERANGES``).
        :param searchdate: Optional reference search date in ``'yyyy-MM-dd'``
            format.
        :return: List of dictionaries containing telemetric records, or
            ``None`` if validation or the request fails.
        """
        if filtertype not in hwc.PARAMVALUE_VALIDFILTERS:
            self.lasterror = f'Invalid filter type: {filtertype}'
            return None

        if timerange not in hwc.PARAMVALUE_TIMERANGES:
            self.lasterror = f'Invalid time range: {timerange}'
            return None

        url = f'{hwc.URL_BASE}{endpoint}'
        params = {
            hwc.PARAM_STATIONID: stationid,
            hwc.PARAM_FILTERTYPE: filtertype,
            hwc.PARAM_TIMERANGE: timerange,
        }
        if searchdate is not None:
            params[hwc.PARAM_SEARCHDATE] = searchdate

        return self._gethidrowebitems(url=url, params=params)

    def _getcatalog(
        self,
        endpoint: str,
        idparam: str | None = None,
        idvalue: int | str | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list | None:
        """Helper method for catalog/lookup endpoints with optional ID and update dates.

        :param endpoint: Relative service path from :class:`HidroWebConsts`.
        :param idparam: Optional query parameter name for the entity identifier.
        :param idvalue: Optional entity identifier value.
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :return: List of dictionaries containing catalog records, or ``None`` on
            failure.
        """
        url = f'{hwc.URL_BASE}{endpoint}'
        params = {}
        if idparam is not None and idvalue is not None:
            params[idparam] = idvalue
        if startdate is not None:
            params[hwc.PARAM_UPDATESTARTDATE] = startdate
        if enddate is not None:
            params[hwc.PARAM_UPDATEENDDATE] = enddate

        return self._gethidrowebitems(url=url, params=params)

    def SetCredentials(self, id: str, password: str):
        """Sets or updates the ANA HidroWeb authentication credentials.

        :param id: ANA HidroWeb user identifier.
        :param password: ANA HidroWeb user password.
        """
        self.id = id
        self.password = password

    def ServiceOAuthPermissoes(
        self, accesstoken: str, clientid: str
    ) -> list | None:
        """Retrieves user permissions using an SSO access token.

        Calls ``/EstacoesTelemetricas/OAUthPermissoes/v1``.

        :param accesstoken: SSO access token passed in the request header.
        :param clientid: SSO client identifier passed in the request header.
        :return: List of dictionaries containing permissions on success, or
            ``None`` if the request or validation fails.
        """
        url = f'{hwc.URL_BASE}{hwc.SERVICE_OAUTHPERMISSOES}'
        headers = {
            hwc.PARAM_ACCESSTOKEN: accesstoken,
            hwc.PARAM_CLIENTID: clientid,
            hwc.PARAM_ACCEPT: hwc.PARAMVALUE_DEFAULTACCEPT,
        }
        return self._gethidrowebitems(url=url, headers=headers)

    def ServiceOAuth(self) -> tuple | None:
        """Authenticates against the HidroWeb OAuth service to obtain a bearer token.

        Calls ``/EstacoesTelemetricas/OAUth/v1``. Reuses the existing token if
        it has not yet expired. On successful authentication, updates internal
        token attributes and persists the cache.

        :return: A 3-element tuple ``(token, tokenauth, tokenexpiry)`` on
            success, or ``None`` if the HTTP request or JSON validation fails.
        """
        if not self._istokenexpired():
            return (self.token, self.tokenauth, self.tokenexpiry)

        self.token = None
        self.tokenauth = None
        self.tokenexpiry = None

        url = f'{hwc.URL_BASE}{hwc.SERVICE_OAUTH}'
        headers = {
            hwc.PARAM_ID: self.id,
            hwc.PARAM_PASSWORD: self.password,
            hwc.PARAM_ACCEPT: hwc.PARAMVALUE_DEFAULTACCEPT,
        }

        resp = requests.get(url=url, headers=headers, timeout=hwc.HTTP_TIMEOUT)
        self.lasthttpresponse = resp.status_code
        if resp.status_code != hwc.HTTP_OK:
            self.lasterror = f'HTTP Error {resp.status_code}: {resp.text}'
            return None

        payload = resp.json()
        if (
            hwc.JSON_STATUS not in payload
            or hwc.JSON_CODE not in payload
            or hwc.JSON_ITEMS not in payload
        ):
            self.lasterror = f'Invalid response structure: {payload}'
            return None

        if (
            payload[hwc.JSON_CODE] != hwc.HTTP_OK
            and payload[hwc.JSON_STATUS] != hwc.JSON_STATUS_OK
        ):
            self.lasterror = (
                'Cannot authenticate: '
                f'{payload[hwc.JSON_MESSAGE] if hwc.JSON_MESSAGE in payload else "Unknown error"}'
            )
            return None

        items = payload[hwc.JSON_ITEMS]
        if (
            hwc.JSON_ITEMS_TOKEN not in items
            or hwc.JSON_ITEMS_TOKENAUTH not in items
            or hwc.JSON_ITEMS_EXPIRY not in items
        ):
            self.lasterror = f'Invalid response structure: {payload}'
            return None

        self.token = items[hwc.JSON_ITEMS_TOKEN]
        self.tokenauth = items[hwc.JSON_ITEMS_TOKENAUTH]
        self.tokenexpiry = items[hwc.JSON_ITEMS_EXPIRY]

        self.lasterror = None
        self._saveoauthcache()
        return (self.token, self.tokenauth, self.tokenexpiry)

    def ServiceHidrosatSerieDados(
        self,
        stationid: str,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves time-series data for a virtual satellite station (HidroSat).

        Calls ``/EstacoesTelemetricas/HidrosatSerieDados/v1`` (limited to
        366 days per request).

        :param stationid: Virtual station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``, e.g., ``'DATA_LEITURA'`` or
            ``'DATA_ULTIMA_ATUALIZACAO'``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing the time-series records, or
            ``None`` if validation or the request fails.
        """
        if filtertype not in hwc.PARAMVALUE_VALIDFILTERS:
            self.lasterror = f'Invalid filter type: {filtertype}'
            return None

        url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROSATSERIEDADOS}'
        params = {
            hwc.PARAM_STATIONID: stationid,
            hwc.PARAM_FILTERTYPE: filtertype,
            hwc.PARAM_STARTDATE: startdate,
            hwc.PARAM_ENDDATE: enddate,
        }
        if starttime is not None:
            params[hwc.PARAM_STARTTIME] = starttime
        if endtime is not None:
            params[hwc.PARAM_ENDTIME] = endtime

        return self._gethidrowebitems(url=url, params=params)

    def ServiceHidrosatInventarioEstacoes(
        self,
        stationid: str | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list | None:
        """Retrieves the inventory of virtual satellite stations (HidroSat).

        Calls ``/EstacoesTelemetricas/HidrosatInventarioEstacoes/v1``.

        :param stationid: Optional virtual station identifier code to filter by.
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :return: List of dictionaries representing matching HidroSat stations,
            or ``None`` on failure.
        """
        return self._getcatalog(
            endpoint=hwc.SERVICE_HIDROSATINVENTARIOESTACOES,
            idparam=hwc.PARAM_STATIONID,
            idvalue=stationid,
            startdate=startdate,
            enddate=enddate,
        )

    def ServiceHidroinfoanaSerieTelemetricaDetalhada(
        self,
        stationid: int,
        filtertype: str,
        timerange: str,
        searchdate: str | None = None,
    ) -> list | None:
        """Retrieves detailed telemetric station time series (adopted and raw data).

        Calls ``/EstacoesTelemetricas/HidroinfoanaSerieTelemetricaDetalhada/v1``
        (limited to 30 days per request).

        :param stationid: Telemetric monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param timerange: Search interval enum value (must be in
            ``hwc.PARAMVALUE_TIMERANGES``, e.g., ``'HORA_1'``, ``'DIAS_7'``).
        :param searchdate: Optional reference search date in ``'yyyy-MM-dd'``
            format.
        :return: List of dictionaries containing detailed telemetric records,
            or ``None`` if validation or the request fails.
        """
        return self._gettelemetricseries(
            endpoint=hwc.SERVICE_HIDROINFOANASERIETELEMETRIADETALHADA,
            stationid=stationid,
            filtertype=filtertype,
            timerange=timerange,
            searchdate=searchdate,
        )

    def ServiceHidroinfoanaSerieTelemetricaAdotada(
        self,
        stationid: int,
        filtertype: str,
        timerange: str,
        searchdate: str | None = None,
    ) -> list | None:
        """Retrieves adopted telemetric station time series (rainfall, level, flow).

        Calls ``/EstacoesTelemetricas/HidroinfoanaSerieTelemetricaAdotada/v1``
        (limited to 30 days per request).

        :param stationid: Telemetric monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param timerange: Search interval enum value (must be in
            ``hwc.PARAMVALUE_TIMERANGES``, e.g., ``'HORA_1'``, ``'DIAS_7'``).
        :param searchdate: Optional reference search date in ``'yyyy-MM-dd'``
            format.
        :return: List of dictionaries containing adopted telemetric records, or
            ``None`` if validation or the request fails.
        """
        return self._gettelemetricseries(
            endpoint=hwc.SERVICE_HIDROINFOANASERIETELEMETRIAADOTADA,
            stationid=stationid,
            filtertype=filtertype,
            timerange=timerange,
            searchdate=searchdate,
        )

    def ServiceHidroUF(
        self,
        ufid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list | None:
        """Lists Brazilian states (Unidades Federativas) registered in the HIDRO database.

        Calls ``/EstacoesTelemetricas/HidroUF/v1``.

        :param ufid: Optional numeric state code (``Código da UF``).
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :return: List of dictionaries containing state records, or ``None`` on
            failure.
        """
        return self._getcatalog(
            endpoint=hwc.SERVICE_HIDROUF,
            idparam=hwc.PARAM_UFID,
            idvalue=ufid,
            startdate=startdate,
            enddate=enddate,
        )

    def ServiceHidroSubBacia(
        self,
        subbasinid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list | None:
        """Lists hydrographic sub-basins registered in the HIDRO database.

        Calls ``/EstacoesTelemetricas/HidroSubBacia/v1``.

        :param subbasinid: Optional numeric sub-basin identifier code.
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :return: List of dictionaries containing sub-basin records, or ``None``
            on failure.
        """
        return self._getcatalog(
            endpoint=hwc.SERVICE_HIDROSUBBACIA,
            idparam=hwc.PARAM_SUBBASINID,
            idvalue=subbasinid,
            startdate=startdate,
            enddate=enddate,
        )

    def ServiceHidroSerieVazao(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves flow rate (vazão) time-series data for conventional stations.

        Calls ``/EstacoesTelemetricas/HidroSerieVazao/v1`` (limited to
        366 days per request).

        :param stationid: Conventional monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing flow rate records, or ``None``
            if validation or the request fails.
        """
        return self._getconventionalseries(
            endpoint=hwc.SERVICE_HIDROSERIEVAZAO,
            stationid=stationid,
            filtertype=filtertype,
            startdate=startdate,
            enddate=enddate,
            starttime=starttime,
            endtime=endtime,
        )

    def ServiceHidroSerieSedimentos(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves sediment time-series data for conventional stations.

        Calls ``/EstacoesTelemetricas/HidroSerieSedimentos/v1`` (limited to
        366 days per request).

        :param stationid: Conventional monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing sediment records, or ``None``
            if validation or the request fails.
        """
        return self._getconventionalseries(
            endpoint=hwc.SERVICE_HIDROSERIESEDIMENTOS,
            stationid=stationid,
            filtertype=filtertype,
            startdate=startdate,
            enddate=enddate,
            starttime=starttime,
            endtime=endtime,
        )

    def ServiceHidroSerieResumoDescarga(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves liquid discharge summary measurements for monitoring stations.

        Calls ``/EstacoesTelemetricas/HidroSerieResumoDescarga/v1`` (limited to
        366 days per request).

        :param stationid: Monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing discharge summary records, or
            ``None`` if validation or the request fails.
        """
        return self._getconventionalseries(
            endpoint=hwc.SERVICE_HIDROSERIERESUMODESCARGA,
            stationid=stationid,
            filtertype=filtertype,
            startdate=startdate,
            enddate=enddate,
            starttime=starttime,
            endtime=endtime,
        )

    def ServiceHidroSerieQA(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves water quality (qualidade de água) time-series data.

        Calls ``/EstacoesTelemetricas/HidroSerieQA/v1`` (limited to 366 days
        per request).

        :param stationid: Conventional monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing water quality records, or
            ``None`` if validation or the request fails.
        """
        return self._getconventionalseries(
            endpoint=hwc.SERVICE_HIDROSERIEQA,
            stationid=stationid,
            filtertype=filtertype,
            startdate=startdate,
            enddate=enddate,
            starttime=starttime,
            endtime=endtime,
        )

    def ServiceHidroSeriePerfilTransversal(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves cross-sectional profile measurements for monitoring stations.

        Calls ``/EstacoesTelemetricas/HidroSeriePerfilTransversal/v1``
        (limited to 366 days per request).

        :param stationid: Monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing cross-sectional profile
            records, or ``None`` if validation or the request fails.
        """
        return self._getconventionalseries(
            endpoint=hwc.SERVICE_HIDROSERIEPERFILTRANSVERSAL,
            stationid=stationid,
            filtertype=filtertype,
            startdate=startdate,
            enddate=enddate,
            starttime=starttime,
            endtime=endtime,
        )

    def ServiceHidroSerieGranulometria(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves granulometry time-series data for monitoring stations.

        Calls ``/EstacoesTelemetricas/HidroSerieGranulometria/v1`` (limited to
        366 days per request).

        :param stationid: Monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing granulometry records, or
            ``None`` if validation or the request fails.
        """
        return self._getconventionalseries(
            endpoint=hwc.SERVICE_HIDROSERIEGRANULOMETRIA,
            stationid=stationid,
            filtertype=filtertype,
            startdate=startdate,
            enddate=enddate,
            starttime=starttime,
            endtime=endtime,
        )

    def ServiceHidroSerieCurvaDescarga(
        self,
        stationid: int,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves rating curve (curva de descarga) series for monitoring stations.

        Calls ``/EstacoesTelemetricas/HidroSerieCurvaDescarga/v1`` (limited to
        366 days per request). Unlike other series endpoints, this service does
        not accept a date filter type parameter.

        :param stationid: Monitoring station identifier code.
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing rating curve records, or
            ``None`` if the request fails.
        """
        url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROSERIECURVADESCARGA}'
        params = {
            hwc.PARAM_STATIONID: stationid,
            hwc.PARAM_STARTDATE: startdate,
            hwc.PARAM_ENDDATE: enddate,
        }
        if starttime is not None:
            params[hwc.PARAM_STARTTIME] = starttime
        if endtime is not None:
            params[hwc.PARAM_ENDTIME] = endtime

        return self._gethidrowebitems(url=url, params=params)

    def ServiceHidroSerieCotas(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves water level (cotas) time-series data for conventional stations.

        Calls ``/EstacoesTelemetricas/HidroSerieCotas/v1`` (limited to
        366 days per request).

        :param stationid: Conventional monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing water level records, or
            ``None`` if validation or the request fails.
        """
        return self._getconventionalseries(
            endpoint=hwc.SERVICE_HIDROSERIECOTAS,
            stationid=stationid,
            filtertype=filtertype,
            startdate=startdate,
            enddate=enddate,
            starttime=starttime,
            endtime=endtime,
        )

    def ServiceHidroSerieChuva(
        self,
        stationid: int,
        filtertype: str,
        startdate: str,
        enddate: str,
        starttime: str | None = None,
        endtime: str | None = None,
    ) -> list | None:
        """Retrieves rainfall (chuva) time-series data for conventional stations.

        Calls ``/EstacoesTelemetricas/HidroSerieChuva/v1`` (limited to
        366 days per request).

        :param stationid: Conventional monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param startdate: Start date in ``'yyyy-MM-dd'`` format.
        :param enddate: End date in ``'yyyy-MM-dd'`` format.
        :param starttime: Optional start time in ``'HH:mm:ss'`` format.
        :param endtime: Optional end time in ``'HH:mm:ss'`` format.
        :return: List of dictionaries containing rainfall records, or ``None``
            if validation or the request fails.
        """
        return self._getconventionalseries(
            endpoint=hwc.SERVICE_HIDROSERIECHUVA,
            stationid=stationid,
            filtertype=filtertype,
            startdate=startdate,
            enddate=enddate,
            starttime=starttime,
            endtime=endtime,
        )

    def ServiceHidroRio(
        self,
        riverid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list | None:
        """Lists water bodies / rivers registered in the HIDRO database.

        Calls ``/EstacoesTelemetricas/HidroRio/v1``.

        :param riverid: Optional numeric river identifier code.
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :return: List of dictionaries containing river records, or ``None`` on
            failure.
        """
        return self._getcatalog(
            endpoint=hwc.SERVICE_HIDRORIO,
            idparam=hwc.PARAM_RIVERID,
            idvalue=riverid,
            startdate=startdate,
            enddate=enddate,
        )

    def ServiceHidroMunicipio(
        self,
        cityid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list | None:
        """Lists municipalities registered in the HIDRO database.

        Note that the HIDRO database uses its own municipality code rather than
        IBGE codes. Calls ``/EstacoesTelemetricas/HidroMunicipio/v1``.

        :param cityid: Optional numeric HIDRO municipality identifier code.
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :return: List of dictionaries containing municipality records, or
            ``None`` on failure.
        """
        return self._getcatalog(
            endpoint=hwc.SERVICE_HIDROMUNICIPIO,
            idparam=hwc.PARAM_CITYID,
            idvalue=cityid,
            startdate=startdate,
            enddate=enddate,
        )

    def ServiceHidroInventarioEstacoes(
        self,
        stationid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
        state: str | None = None,
        basinid: int | None = None,
    ) -> list | None:
        """Lists monitoring stations from the HIDRO inventory.

        Calls ``/EstacoesTelemetricas/HidroInventarioEstacoes/v1``. Requires at
        least one of ``stationid``, ``state``, or ``basinid`` to be specified.

        :param stationid: Optional monitoring station identifier code.
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :param state: Optional two-letter state abbreviation (e.g., ``'SP'``).
        :param basinid: Optional hydrographic basin identifier code.
        :return: List of dictionaries containing station inventory records, or
            ``None`` if required filters are missing or the request fails.
        """
        if stationid is None and state is None and basinid is None:
            self.lasterror = (
                'At least one of stationid, state or basinid must be provided'
            )
            return None

        if state is not None and state not in hwc.PARAMVALUE_VALIDSTATES:
            self.lasterror = f'Invalid state abbreviation: {state}'
            return None

        url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROINVENTARIOESTACOES}'
        params = {}
        if stationid is not None:
            params[hwc.PARAM_STATIONID] = stationid
        if startdate is not None:
            params[hwc.PARAM_UPDATESTARTDATE] = startdate
        if enddate is not None:
            params[hwc.PARAM_UPDATEENDDATE] = enddate
        if state is not None:
            params[hwc.PARAM_STATE] = state
        if basinid is not None:
            params[hwc.PARAM_BASINID] = basinid

        return self._gethidrowebitems(url=url, params=params)

    def ServiceHidroEntidade(
        self,
        entityid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list | None:
        """Lists responsible and operating entities registered in the HIDRO database.

        Calls ``/EstacoesTelemetricas/HidroEntidade/v1``.

        :param entityid: Optional numeric entity identifier code.
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :return: List of dictionaries containing entity records, or ``None`` on
            failure.
        """
        return self._getcatalog(
            endpoint=hwc.SERVICE_HIDROENTIDADE,
            idparam=hwc.PARAM_ENTITYID,
            idvalue=entityid,
            startdate=startdate,
            enddate=enddate,
        )

    def ServiceHidroBacia(
        self,
        basinid: int | None = None,
        startdate: str | None = None,
        enddate: str | None = None,
    ) -> list | None:
        """Lists hydrographic basins registered in the HIDRO database.

        Calls ``/EstacoesTelemetricas/HidroBacia/v1``.

        :param basinid: Optional numeric hydrographic basin identifier code.
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :return: List of dictionaries containing basin records, or ``None`` on
            failure.
        """
        return self._getcatalog(
            endpoint=hwc.SERVICE_HIDROBACIA,
            idparam=hwc.PARAM_BASINID,
            idvalue=basinid,
            startdate=startdate,
            enddate=enddate,
        )


if __name__ == '__main__':
    id = os.environ['HIDROWEBID']
    passwd = os.environ['HIDROWEBPASSWD']
    hidroweb = HidroWebWrapper(id, passwd, True)
    print(hidroweb.ServiceHidroUF())