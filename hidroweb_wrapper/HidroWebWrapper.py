# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Synchronous wrapper for accessing the ANA HidroWeb API.

This module provides the :class:`HidroWebWrapper` class to handle OAuth
authentication, local token caching, and data retrieval from the Brazilian
National Water and Sanitation Agency (ANA) HidroWeb endpoints.
"""

from configparser import ConfigParser
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import requests

from HidroWebConsts import HidroWebConsts as hwc


class HidroWebWrapper:
  """Synchronous client wrapper for the ANA HidroWeb REST API.

  Manages OAuth token lifecycle, optional disk caching for authentication
  tokens, and standardized GET requests across HidroWeb telemetry and
  inventory services.
  """

  def __init__(self, id: str, password: str, authcache: bool = False):
    """Initializes the HidroWebWrapper instance with user credentials.

    :param id: ANA HidroWeb user identifier (Identificador).
    :param password: ANA HidroWeb user password (Senha).
    :param authcache: If True, loads and persists the OAuth token to a local cache file (``.oauthcache.json``). Defaults to False.
    """
    self.SetCredentials(id, password)

    self.authcache = authcache
    self._loadoauthcache()

    self.lasthttpresponse: int | None = None
    self.lasterror: str | None = None

  def _saveoauthcache(self):
    """Saves the current OAuth token, authentication token, and expiry to disk.
    Writes the payload as UTF-8 JSON to ``.oauthcache.json``.
    """
    if self.authcache:
      return

    filename = '.oauthcache.json'
    cache = Path(filename)
    payload = {
        'token': self.token,
        'tokenauth': self.tokenauth,
        'tokenexpiry': self.tokenexpiry,
    }
    cache.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8'
    )

  def _loadoauthcache(self) -> tuple | None:
    """Loads cached OAuth credentials from ``.oauthcache.json`` if enabled and present.

    :return: A 3-element tuple ``(token, tokenauth, tokenexpiry)`` if cache loading succeeds, or ``None`` if disabled or the cache file does not exist.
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

    :return: ``True`` if the token is missing or expired (a new token is needed), ``False`` otherwise.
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
    )  # Consider token expired if less than 60 seconds left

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
    :return: List of dictionaries from the JSON ``items`` field on success, or
      ``None`` if authentication, HTTP status, or payload validation fails.
    """
    if self._istokenexpired() and self.ServiceOAuth() is None:
      self.lasterror = (
          'Token expired and failed to refresh'
          f' token{" - " + self.lasterror if self.lasterror else ""}'
      )
      return None

    if headers is None:
      headers = {}
    headers[hwc.PARAM_AUTHORIZATION] = (
        f'{hwc.PARAM_AUTHORIZATION_BEARER}{self.tokenauth}'
    )

    print('GET URL:', url)
    print('GET Headers:', headers)
    print('GET Params:', params)

    resp = requests.get(
        url, headers=headers, params=params, timeout=hwc.HTTP_TIMEOUT
    )
    print('GET Resp:', resp)
    self.lasthttpresponse = resp.status_code
    print('resp.status_code: ', resp.status_code)
    if resp.status_code != hwc.HTTP_OK:
      self.lasterror = f'HTTP Error {resp.status_code}: {resp.text}'
      return None

    json = resp.json()
    print('GET JSON:', json)
    if (
        hwc.JSON_STATUS not in json
        or hwc.JSON_CODE not in json
        or hwc.JSON_ITEMS not in json
    ):
      self.lasterror = f'Invalid response structure: {json}'
      return None

    if hwc.JSON_ITEMS not in json:
      self.lasterror = f'Invalid response structure: {json}'
      return None

    return json[hwc.JSON_ITEMS]

  def SetCredentials(self, id: str, password: str):
    """Sets or updates the ANA HidroWeb authentication credentials.

    :param id: ANA HidroWeb user identifier.
    :param password: ANA HidroWeb user password.
    """
    self.id = id
    self.password = password

  def ServiceOAuth(self) -> tuple | None:
    """Authenticates against the HidroWeb OAuth service to obtain a bearer token.
    Reuses the existing token if it has not yet expired. On successful
    authentication, updates internal token attributes and persists the cache.

    :return: A 3-element tuple ``(token, tokenauth, tokenexpiry)`` on success, or ``None`` if the HTTP request or JSON validation fails.
    """
    # this is an unusual kind of service, so everything is done right here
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

    print('OAuth URL: ', url)
    print('OAuth HEADERS: ', headers)

    resp = requests.get(url=url, headers=headers, timeout=15)
    print('OAuth RESPONSE: ', resp)
    self.lasthttpresponse = resp.status_code
    if resp.status_code != hwc.HTTP_OK:
      self.lasterror = f'HTTP Error {resp.status_code}: {resp.text}'
      return None

    json = resp.json()
    print('OAuth JSON: ', json)
    if (
        hwc.JSON_STATUS not in json
        or hwc.JSON_CODE not in json
        or hwc.JSON_ITEMS not in json
    ):
      self.lasterror = f'Invalid response structure: {json}'
      return None

    if (
        json[hwc.JSON_CODE] != hwc.HTTP_OK
        and json[hwc.JSON_STATUS] != hwc.JSON_STATUS_OK
    ):
      self.lasterror = (
          f'Cannot authenticate:'
          f' {json[hwc.JSON_MESSAGE] if "message" in json else "Unknown error"}'
      )
      return None

    if hwc.JSON_ITEMS not in json:
      self.lasterror = f'Invalid response structure: {json}'
      return None

    items = json[hwc.JSON_ITEMS]
    if (
        hwc.JSON_ITEMS_TOKEN not in items
        or hwc.JSON_ITEMS_TOKENAUTH not in items
        or hwc.JSON_ITEMS_EXPIRY not in items
    ):
      self.lasterror = f'Invalid response structure: {json}'
      return None

    self.token = items[hwc.JSON_ITEMS_TOKEN]
    self.tokenauth = items[hwc.JSON_ITEMS_TOKENAUTH]
    self.tokenexpiry = items[hwc.JSON_ITEMS_EXPIRY]

    print('OAuth TUPLE: ', (self.token, self.tokenauth, self.tokenexpiry))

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

    :param stationid: Virtual station identifier code.
    :param filtertype: Date filter mode (must be in ``hwc.PARAMVALUE_VALIDFILTERS``).
    :param startdate: Start date in ``'yyyy-MM-dd'`` format.
    :param enddate: End date in ``'yyyy-MM-dd'`` format.
    :param starttime: Optional start time in ``'HH:mm:ss'`` format.
    :param endtime: Optional end time in ``'HH:mm:ss'`` format.
    :return: List of dictionaries containing the time-series records, or ``None`` if validation or the request fails.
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

    :param stationid: Optional virtual station identifier code to filter by.
    :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
    :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
    :return: List of dictionaries representing matching HidroSat stations, or ``None`` on failure.
    """
    url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROSATINVENTARIOESTACOES}'
    params = {}
    if stationid is not None:
      params[hwc.PARAM_STATIONID] = stationid
    if startdate is not None:
      params[hwc.PARAM_UPDATESTARTDATE] = startdate
    if enddate is not None:
      params[hwc.PARAM_UPDATEENDDATE] = enddate

    return self._gethidrowebitems(url=url, params=params)

  def ServiceHidroUF(
      self,
      state: str | None = None,
      startdate: str | None = None,
      enddate: str | None = None,
  ) -> list | None:
    """Lists Brazilian states (Unidades Federativas) registered in the HIDRO database.

    :param state: Optional two-letter state abbreviation (e.g., ``'SP'``).
    :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
    :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
    :return: List of dictionaries containing state records, or ``None`` on failure.
    """
    url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROUF}'
    params = {}
    if state is not None:
      params[hwc.PARAM_STATE] = state
    if startdate is not None:
      params[hwc.PARAM_UPDATESTARTDATE] = startdate
    if enddate is not None:
      params[hwc.PARAM_UPDATEENDDATE] = enddate

    return self._gethidrowebitems(url=url, params=params)

  def ServiceHidroSubBacia(
      self,
      subbasinid: int | None = None,
      startdate: str | None = None,
      enddate: str | None = None,
  ) -> list | None:
    """Lists hydrographic sub-basins registered in the HIDRO database.

    :param subbasinid: Optional numeric sub-basin identifier code.
    :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
    :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
    :return: List of dictionaries containing sub-basin records, or ``None`` on failure.
    """
    url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROSUBBACIA}'
    params = {}
    if subbasinid is not None:
      params[hwc.PARAM_SUBBASINID] = subbasinid
    if startdate is not None:
      params[hwc.PARAM_UPDATESTARTDATE] = startdate
    if enddate is not None:
      params[hwc.PARAM_UPDATEENDDATE] = enddate

    return self._gethidrowebitems(url=url, params=params)


  def ServiceHidroSubBacia(
      self,
      subbasinid: int | None = None,
      startdate: str | None = None,
      enddate: str | None = None,
  ) -> list | None:
    """Lists hydrographic sub-basins registered in the HIDRO database.

    :param subbasinid: Optional numeric sub-basin identifier code.
    :param startdate: Optional update start date in ``'yyyy-MM-dd'`` format.
    :param enddate: Optional update end date in ``'yyyy-MM-dd'`` format.
    :return: List of dictionaries containing sub-basin records, or ``None`` on
      failure.
    """
    url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROSUBBACIA}'
    params = {}
    if subbasinid is not None:
      params[hwc.PARAM_SUBBASINID] = subbasinid
    if startdate is not None:
      params[hwc.PARAM_UPDATESTARTDATE] = startdate
    if enddate is not None:
      params[hwc.PARAM_UPDATEENDDATE] = enddate

    return self._gethidrowebitems(url=url, params=params)

  def ServiceHidroBacia(
      self, startdate: str, enddate: str, basinid: str | None = None
  ) -> list | None:
    """Lists hydrographic basins registered in the HIDRO database.

    :param startdate: Update start date in ``'yyyy-MM-dd'`` format.
    :param enddate: Update end date in ``'yyyy-MM-dd'`` format.
    :param basinid: Optional hydrographic basin identifier code.
    :return: List of dictionaries containing basin records, or ``None`` on
      failure.
    """
    url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROBACIA}'
    params = {
        hwc.PARAM_UPDATESTARTDATE: startdate,
        hwc.PARAM_UPDATEENDDATE: enddate,
    }
    if basinid is not None:
      params[hwc.PARAM_BASINID] = basinid

    return self._gethidrowebitems(url, params)

  def ServiceHidroInventarioEstacoes(
      self,
      stationid: int | None = None,
      startdate: str | None = None,
      enddate: str | None = None,
      state: str | None = None,
      basinid: int | None = None,
  ) -> list | None:
    """Lists monitoring stations from the HIDRO inventory.

    Requires at least one of ``stationid``, ``state``, or ``basinid`` to be
    specified.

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


if __name__ == '__main__':
  id = os.environ['HIDROWEBID']
  passwd = os.environ['HIDROWEBPASSWD']
  hidroweb = HidroWebWrapper(id, passwd, True)
  print(hidroweb.ServiceHidroUF())
