# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Synchronous wrapper for accessing the ANA HidroWeb API.

This module provides the :class:`HidroWebWrapper` class to handle OAuth
authentication, local token caching, and data retrieval across all 21
endpoints of the Brazilian National Water and Sanitation Agency (ANA)
HidroWeb REST API.

Compatible with both CPython (3.10+) and MicroPython (e.g., ESP-32).
On MicroPython, ensure the RTC is synchronized via NTP (e.g., ``ntptime.settime()``)
so OAuth token expiration checks use accurate UTC time.
"""

import gc
import sys
import time

_IS_MICROPYTHON = (
    hasattr(sys, 'implementation')
    and sys.implementation.name == 'micropython'
)

if _IS_MICROPYTHON:
    try:
        import json
    except ImportError:
        import ujson as json  # type: ignore[import-not-found]
    try:
        import requests
    except ImportError:
        import urequests as requests  # type: ignore[import-not-found]
else:
    import json
    import requests

from .HidroWebConsts import HidroWebConsts as hwc

_MONTHS = {
    'Jan': 1,
    'Feb': 2,
    'Mar': 3,
    'Apr': 4,
    'May': 5,
    'Jun': 6,
    'Jul': 7,
    'Aug': 8,
    'Sep': 9,
    'Oct': 10,
    'Nov': 11,
    'Dec': 12,
}


_MAX_SERIES_DAYS = 366

_DAYS_IN_MONTH = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)


def _is_ascii_digits(text):
    """Returns True if ``text`` is non-empty and contains only ASCII digits."""
    if not text:
        return False
    for ch in text:
        if ch < '0' or ch > '9':
            return False
    return True


def _days_in_month(year, month):
    """Returns the number of days in the given Gregorian year and month."""
    if month == 2 and (
        (year % 4 == 0 and year % 100 != 0) or (year % 400 == 0)
    ):
        return 29
    return _DAYS_IN_MONTH[month - 1]


def _days_from_civil(year, month, day):
    """Returns days since 1970-01-01 using Howard Hinnant's algorithm."""
    if month <= 2:
        year -= 1
    era = year // 400
    yoe = year - era * 400
    mp = month - 3 if month > 2 else month + 9
    doy = (153 * mp + 2) // 5 + day - 1
    doe = yoe * 365 + yoe // 4 - yoe // 100 + doy
    return era * 146097 + doe - 719468


def _parse_iso_date(date_str):
    """Validates a ``'yyyy-MM-dd'`` string and returns days since 1970-01-01."""
    if (
        not isinstance(date_str, str)
        or len(date_str) != 10
        or date_str[4] != '-'
        or date_str[7] != '-'
    ):
        raise ValueError(f'Invalid date format (expected yyyy-MM-dd): {date_str}')

    y_str = date_str[0:4]
    m_str = date_str[5:7]
    d_str = date_str[8:10]
    if not (_is_ascii_digits(y_str) and _is_ascii_digits(m_str) and _is_ascii_digits(d_str)):
        raise ValueError(f'Invalid date format (expected yyyy-MM-dd): {date_str}')

    year = int(y_str)
    month = int(m_str)
    day = int(d_str)
    if month < 1 or month > 12:
        raise ValueError(f'Invalid month in date: {date_str}')
    max_day = _days_in_month(year, month)
    if day < 1 or day > max_day:
        raise ValueError(f'Invalid day in date: {date_str}')

    return _days_from_civil(year, month, day)


def _parse_iso_time(time_str):
    """Validates a ``'HH:mm:ss'`` string and returns seconds since midnight."""
    if (
        not isinstance(time_str, str)
        or len(time_str) != 8
        or time_str[2] != ':'
        or time_str[5] != ':'
    ):
        raise ValueError(f'Invalid time format (expected HH:mm:ss): {time_str}')

    h_str = time_str[0:2]
    m_str = time_str[3:5]
    s_str = time_str[6:8]
    if not (_is_ascii_digits(h_str) and _is_ascii_digits(m_str) and _is_ascii_digits(s_str)):
        raise ValueError(f'Invalid time format (expected HH:mm:ss): {time_str}')

    hour = int(h_str)
    minute = int(m_str)
    second = int(s_str)
    if hour > 23 or minute > 59 or second > 59:
        raise ValueError(f'Invalid time value: {time_str}')

    return hour * 3600 + minute * 60 + second


def _utc_tuple_to_seconds(year, month, day, hour, minute, second):
    """Converts a UTC date/time tuple to seconds since 1970-01-01 UTC."""
    return (
        _days_from_civil(year, month, day) * 86400
        + hour * 3600
        + minute * 60
        + second
    )


def _parse_ana_timestamp(timestamp):
    """Parses an ANA OAuth timestamp string into UTC epoch seconds (1970 base).

    Supports formats such as ``'Mon Dec 26 04:01:55 GMT+00:00 2026'``,
    ``'Mon Dec 26 01:01:55 GMT-03:00 2026'``, ``'GMT+0000'``, and ``'UTC'``.

    :param timestamp: Raw ``validade`` string returned by the OAuth endpoint.
    :return: Seconds since ``1970-01-01T00:00:00Z`` as an ``int``.
    """
    parts = timestamp.strip().split()
    if len(parts) != 6:
        raise ValueError('Unexpected timestamp format: ' + str(timestamp))

    month = _MONTHS.get(parts[1])
    if month is None:
        raise ValueError('Unknown month in timestamp: ' + parts[1])

    day = int(parts[2])
    time_parts = parts[3].split(':')
    if len(time_parts) != 3:
        raise ValueError('Invalid time in timestamp: ' + parts[3])
    hour = int(time_parts[0])
    minute = int(time_parts[1])
    second = int(time_parts[2])

    tz_str = parts[4]
    tz_offset = 0
    if tz_str.startswith('GMT') or tz_str.startswith('UTC'):
        off = tz_str[3:]
    elif tz_str == 'Z':
        off = ''
    else:
        off = tz_str

    if off:
        sign = 1 if off[0] == '+' else (-1 if off[0] == '-' else 0)
        if sign == 0:
            raise ValueError('Invalid timezone offset: ' + tz_str)
        digits = off[1:].replace(':', '')
        if len(digits) != 4:
            raise ValueError('Invalid timezone offset: ' + tz_str)
        tz_offset = sign * (int(digits[:2]) * 3600 + int(digits[2:4]) * 60)

    year = int(parts[5])
    return _utc_tuple_to_seconds(year, month, day, hour, minute, second) - tz_offset


def _urlquote(value):
    """Percent-encodes a query key or value as UTF-8 bytes."""
    data = str(value).encode('utf-8')
    out = []
    for b in data:
        if (
            (65 <= b <= 90)
            or (97 <= b <= 122)
            or (48 <= b <= 57)
            or b in (45, 95, 46, 126)
        ):
            out.append(chr(b))
        else:
            out.append('%%%02X' % b)
    return ''.join(out)


def _build_url(url, params):
    """Appends UTF-8 URL-encoded query parameters to ``url``."""
    if not params:
        return url
    parts = []
    for key, value in params.items():
        parts.append(_urlquote(key) + '=' + _urlquote(value))
    sep = '&' if '?' in url else '?'
    return url + sep + '&'.join(parts)


class HidroWebWrapper:
    """Synchronous client wrapper for the ANA HidroWeb REST API.

    Manages OAuth token lifecycle, optional disk caching for authentication
    tokens, and standardized GET requests across HidroWeb telemetry,
    conventional series, satellite series, and catalog services.
    """

    def __init__(self, id, password, authcache=False):
        """Initializes the HidroWebWrapper instance with user credentials.

        :param id: ANA HidroWeb user identifier (Identificador).
        :param password: ANA HidroWeb user password (Senha).
        :param authcache: If True, loads and persists the OAuth token to a local
            cache file (``.oauthcache.json``). Defaults to False.
        """
        self.SetCredentials(id, password)

        self.token = None
        self.tokenauth = None
        self.tokenexpiry = None

        self.authcache = authcache
        self._loadoauthcache()

        self.lasthttpresponse = None
        self.lasterror = None

    def _saveoauthcache(self):
        """Saves the current OAuth token, authentication token, and expiry to disk.

        Writes the payload as UTF-8 JSON to ``.oauthcache.json`` when
        ``authcache`` is enabled.
        """
        if not self.authcache:
            return

        filename = '.oauthcache.json'
        payload = {
            'token': self.token,
            'tokenauth': self.tokenauth,
            'tokenexpiry': self.tokenexpiry,
        }
        try:
            if _IS_MICROPYTHON:
                data = json.dumps(payload)
                with open(filename, 'w') as cache:
                    cache.write(data)
            else:
                data = json.dumps(payload, ensure_ascii=False, indent=2)
                with open(filename, 'w', encoding='utf-8') as cache:
                    cache.write(data)
        except OSError as exc:
            self.lasterror = f'Failed to save OAuth cache: {exc}'

    def _loadoauthcache(self):
        """Loads cached OAuth credentials from ``.oauthcache.json`` if enabled and present.

        :return: A 3-element tuple ``(token, tokenauth, tokenexpiry)`` if cache
            loading succeeds, or ``None`` if disabled, missing, or unreadable.
        """
        if not self.authcache:
            return None

        filename = '.oauthcache.json'
        try:
            if _IS_MICROPYTHON:
                with open(filename, 'r') as cache:
                    payload = json.loads(cache.read())
            else:
                with open(filename, 'r', encoding='utf-8') as cache:
                    payload = json.loads(cache.read())
        except (OSError, ValueError):
            return None

        self.token = payload.get('token', None)
        self.tokenauth = payload.get('tokenauth', None)
        self.tokenexpiry = payload.get('tokenexpiry', None)

        return (self.token, self.tokenauth, self.tokenexpiry)

    def _istokenexpired(self):
        """Checks whether the current OAuth token is missing or near expiration.

        Applies a safety buffer defined by ``hwc.AUTH_TOKENMARGIN`` seconds before
        the actual expiration timestamp. Uses pure-UTC integer arithmetic so
        CPython (1970 epoch) and MicroPython/ESP-32 (2000 epoch) behave
        identically regardless of local timezone.

        :return: ``True`` if the token is missing, invalid, or expired (a new
            token is needed), ``False`` otherwise.
        """
        if self.token is None or self.tokenauth is None or self.tokenexpiry is None:
            return True

        try:
            tsexpiry = _parse_ana_timestamp(self.tokenexpiry)
        except ValueError:
            return True

        now = time.gmtime()
        tsnow = _utc_tuple_to_seconds(
            now[0], now[1], now[2], now[3], now[4], now[5]
        )

        return tsnow >= (tsexpiry - hwc.AUTH_TOKENMARGIN)

    def _httpget(self, url, headers=None, params=None):
        """Executes an HTTP GET request compatible with CPython and MicroPython.

        On MicroPython, query parameters are manually URL-encoded because
        ``urequests`` does not support ``params=``, falls back if ``timeout=``
        is unsupported by older firmware, always closes the response socket,
        and triggers ``gc.collect()`` after closing.

        :param url: Target endpoint URL.
        :param headers: Optional HTTP headers dictionary.
        :param params: Optional query string parameters dictionary.
        :return: Parsed JSON payload on HTTP 200, or ``None`` on error (with
            ``lasthttpresponse`` and ``lasterror`` updated).
        """
        resp = None
        try:
            if _IS_MICROPYTHON:
                full_url = _build_url(url, params)
                try:
                    resp = requests.get(
                        full_url, headers=headers, timeout=hwc.HTTP_TIMEOUT
                    )
                except TypeError:
                    resp = requests.get(full_url, headers=headers)
            elif params is None:
                resp = requests.get(
                    url=url, headers=headers, timeout=hwc.HTTP_TIMEOUT
                )
            else:
                resp = requests.get(
                    url, headers=headers, params=params, timeout=hwc.HTTP_TIMEOUT
                )

            self.lasthttpresponse = resp.status_code
            if resp.status_code != hwc.HTTP_OK:
                self.lasterror = f'HTTP Error {resp.status_code}: {resp.text}'
                return None

            return resp.json()
        except ValueError as exc:
            self.lasterror = f'Invalid JSON response: {exc}'
            return None
        except OSError as exc:
            self.lasthttpresponse = None
            self.lasterror = f'Request error: {exc}'
            return None
        finally:
            if resp is not None and hasattr(resp, 'close'):
                resp.close()
            if _IS_MICROPYTHON:
                gc.collect()

    def _set_validation_error(self, message):
        """Records a client-side validation error and clears ``lasthttpresponse``."""
        self.lasthttpresponse = None
        self.lasterror = message
        return None

    def _validate_date_range(
        self, startdate, enddate, starttime=None, endtime=None, max_days=None
    ):
        """Validates ISO date/time parameters, ordering, and optional day span."""
        start_day = None
        end_day = None
        start_sec = None
        end_sec = None

        try:
            if startdate is not None:
                start_day = _parse_iso_date(startdate)
            if enddate is not None:
                end_day = _parse_iso_date(enddate)
            if starttime is not None:
                start_sec = _parse_iso_time(starttime)
            if endtime is not None:
                end_sec = _parse_iso_time(endtime)
        except ValueError as exc:
            self._set_validation_error(str(exc))
            return False

        if start_day is not None and end_day is not None:
            if start_day > end_day:
                self._set_validation_error(
                    f'startdate ({startdate}) must not be after enddate ({enddate})'
                )
                return False
            if max_days is not None and (end_day - start_day + 1) > max_days:
                self._set_validation_error(
                    f'Date range exceeds maximum of {max_days} days'
                )
                return False
            if (
                start_day == end_day
                and start_sec is not None
                and end_sec is not None
                and start_sec > end_sec
            ):
                self._set_validation_error(
                    f'starttime ({starttime}) must not be after endtime ({endtime})'
                )
                return False

        return True

    def _gethidrowebitems(self, url, headers=None, params=None):
        """Performs an authenticated GET request to a HidroWeb API endpoint.

        Automatically refreshes the OAuth bearer token if it has expired before
        issuing the request, and retries once if the server responds with
        HTTP 401 (e.g., token revoked early or minor clock skew). Does not
        mutate the caller-provided ``headers`` dictionary.

        :param url: Target endpoint URL.
        :param headers: Optional HTTP headers dictionary to merge with
            authorization.
        :param params: Optional query string parameters dictionary.
        :return: List of items from the JSON ``items`` field on success, or
            ``None`` if authentication, HTTP status, or payload validation
            fails.
        """
        if self._istokenexpired() and self.ServiceOAuth() is None:
            detail = f' - {self.lasterror}' if self.lasterror else ''
            self.lasterror = f'Token expired and failed to refresh token{detail}'
            return None

        req_headers = dict(headers) if headers is not None else {}
        req_headers[hwc.PARAM_AUTHORIZATION] = (
            f'{hwc.PARAM_AUTHORIZATION_BEARER}{self.tokenauth}'
        )

        payload = self._httpget(url, headers=req_headers, params=params)
        if payload is None and self.lasthttpresponse == hwc.HTTP_UNAUTHORIZED:
            self.token = None
            self.tokenauth = None
            self.tokenexpiry = None
            if self.ServiceOAuth() is None:
                detail = f' - {self.lasterror}' if self.lasterror else ''
                self.lasterror = (
                    f'Unauthorized (401) and failed to refresh token{detail}'
                )
                return None
            req_headers[hwc.PARAM_AUTHORIZATION] = (
                f'{hwc.PARAM_AUTHORIZATION_BEARER}{self.tokenauth}'
            )
            payload = self._httpget(url, headers=req_headers, params=params)

        if payload is None:
            return None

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
        endpoint,
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
            return self._set_validation_error(f'Invalid filter type: {filtertype}')

        if not self._validate_date_range(
            startdate, enddate, starttime, endtime, max_days=_MAX_SERIES_DAYS
        ):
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
        endpoint,
        stationid,
        filtertype,
        timerange,
        searchdate=None,
    ):
        """Helper method for telemetric station time-series endpoints.

        Validates ``filtertype`` and ``timerange`` against allowed enum values
        and issues the GET request.

        :param endpoint: Relative service path from :class:`HidroWebConsts`.
        :param stationid: Telemetric monitoring station identifier code.
        :param filtertype: Date filter mode (must be in
            ``hwc.PARAMVALUE_VALIDFILTERS``).
        :param timerange: Search interval enum value (must be in
            ``hwc.PARAMVALUE_VALIDTIMERANGES``).
        :param searchdate: Optional reference search date in ``'yyyy-MM-dd'``
            format.
        :return: List of dictionaries containing telemetric records, or
            ``None`` if validation or the request fails.
        """
        if filtertype not in hwc.PARAMVALUE_VALIDFILTERS:
            return self._set_validation_error(f'Invalid filter type: {filtertype}')

        if timerange not in hwc.PARAMVALUE_VALIDTIMERANGES:
            return self._set_validation_error(f'Invalid time range: {timerange}')

        if searchdate is not None:
            try:
                _parse_iso_date(searchdate)
            except ValueError as exc:
                return self._set_validation_error(str(exc))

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
        endpoint,
        idparam=None,
        idvalue=None,
        startdate=None,
        enddate=None,
    ):
        """Helper method for catalog/lookup endpoints with optional ID and update dates.

        :param endpoint: Relative service path from :class:`HidroWebConsts`.
        :param idparam: Optional query parameter name for the entity identifier.
        :param idvalue: Optional entity identifier value.
        :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
        :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
        :return: List of dictionaries containing catalog records, or ``None`` on
            failure.
        """
        if not self._validate_date_range(startdate, enddate):
            return None

        url = f'{hwc.URL_BASE}{endpoint}'
        params = {}
        if idparam is not None and idvalue is not None:
            params[idparam] = idvalue
        if startdate is not None:
            params[hwc.PARAM_UPDATESTARTDATE] = startdate
        if enddate is not None:
            params[hwc.PARAM_UPDATEENDDATE] = enddate

        return self._gethidrowebitems(url=url, params=params)

    def SetCredentials(self, id, password):
        """Sets or updates the ANA HidroWeb authentication credentials.

        :param id: ANA HidroWeb user identifier.
        :param password: ANA HidroWeb user password.
        """
        self.id = id
        self.password = password

    def ServiceOAuthPermissoes(self, accesstoken, clientid):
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
            hwc.PARAM_ACCEPT: hwc.PARAMVALUE_ACCEPT_DEFAULT,
        }
        return self._gethidrowebitems(url=url, headers=headers)

    def ServiceOAuth(self):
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
            hwc.PARAM_ACCEPT: hwc.PARAMVALUE_ACCEPT_DEFAULT,
        }

        payload = self._httpget(url=url, headers=headers)
        if payload is None:
            return None

        if (
            hwc.JSON_STATUS not in payload
            or hwc.JSON_CODE not in payload
            or hwc.JSON_ITEMS not in payload
        ):
            self.lasterror = f'Invalid response structure: {payload}'
            return None

        if (
            payload[hwc.JSON_CODE] != hwc.HTTP_OK
            or payload[hwc.JSON_STATUS] != hwc.JSON_STATUS_OK
        ):
            msg = payload.get(hwc.JSON_MESSAGE, 'Unknown error')
            self.lasterror = f'Cannot authenticate: {msg}'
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
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
            return self._set_validation_error(f'Invalid filter type: {filtertype}')

        if not self._validate_date_range(
            startdate, enddate, starttime, endtime, max_days=_MAX_SERIES_DAYS
        ):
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
        stationid=None,
        startdate=None,
        enddate=None,
    ):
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
        stationid,
        filtertype,
        timerange,
        searchdate=None,
    ):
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
        stationid,
        filtertype,
        timerange,
        searchdate=None,
    ):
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
        ufid=None,
        startdate=None,
        enddate=None,
    ):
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
        subbasinid=None,
        startdate=None,
        enddate=None,
    ):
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
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
        stationid,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
        if not self._validate_date_range(
            startdate, enddate, starttime, endtime, max_days=_MAX_SERIES_DAYS
        ):
            return None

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
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
        stationid,
        filtertype,
        startdate,
        enddate,
        starttime=None,
        endtime=None,
    ):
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
        riverid=None,
        startdate=None,
        enddate=None,
    ):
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
        cityid=None,
        startdate=None,
        enddate=None,
    ):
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
        stationid=None,
        startdate=None,
        enddate=None,
        state=None,
        basinid=None,
    ):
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
            return self._set_validation_error(
                'At least one of stationid, state or basinid must be provided'
            )

        if state is not None and state not in hwc.PARAMVALUE_VALIDSTATES:
            return self._set_validation_error(
                f'Invalid state abbreviation: {state}'
            )

        if not self._validate_date_range(startdate, enddate):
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
        entityid=None,
        startdate=None,
        enddate=None,
    ):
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
        basinid=None,
        startdate=None,
        enddate=None,
    ):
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
    import os

    id = os.environ['HIDROWEBID']
    passwd = os.environ['HIDROWEBPASSWD']
    hidroweb = HidroWebWrapper(id, passwd, True)
    print(hidroweb.ServiceHidroUF())