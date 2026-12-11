# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT

import json
import os
import requests
import re

from configparser import ConfigParser
from datetime import datetime, timezone, timedelta
from pathlib import Path

from HidroWebConsts import HidroWebConsts as hwc

class HidroWebWrapper : 

    def __init__(self, id: str, password: str, authcache: bool = False):
        """
        Initializes the HidroWeb class with the given configuration file.
        :param id: ANA HidroWeb ID
        :param password: ANA HidroWeb password
        :param authcache: If true will save OAuthCache
        """
        self.SetCredentials(id, password)

        self.authcache = authcache
        self._loadoauthcache()

        self.lasthttpresponse: int | None = None
        self.lasterror: str | None  = None

    def _saveoauthcache(self): 
        """
        Save OAuth token authentication cache
        """
        if self.authcache: 
            return 
        
        filename = '.oauthcache.json'
        cache = Path(filename)
        payload = {
            'token': self.token, 
            'tokenauth': self.tokenauth, 
            'tokenexpiry': self.tokenexpiry
        }
        cache.write_text(json.dumps(
            payload, 
            ensure_ascii=False, 
            indent=2
        ), encoding='utf-8')

    def _loadoauthcache(self) -> tuple | None: 
        """
        Load OAuth token authentication cache
        :return: Tuple containing Token Token Authentication and Token Expiry
        """
        if not self.authcache : 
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
        """
        Checks if OAuth token is expired
        :return: True if token is expired and a new token is needed, False otherwise
        """

        if self.token is None or self.tokenauth is None or self.tokenexpiry is None:
            return True

        timestamp = re.sub(
            r'GMT([+-]\d{2}):(\d{2})', r'\1\2', 
            self.tokenexpiry
            ).strip()
        tsexpriry = datetime.strptime(timestamp, '%a %b %d %H:%M:%S %z %Y')
        tsnow = datetime.now(timezone.utc)
        
        return tsnow >= (tsexpriry - timedelta(seconds=hwc.AUTH_TOKENMARGIN))  # Consider token expired if less than 60 seconds left

    def _gethidrowebitems(self, url: str, headers: dict | None = None, params: dict | None = None) -> list | None:
        """
        Performs a GET request to the HidroWeb API with the given URL, headers, and parameters.
        :param url: The URL to send the GET request to
        :param headers: Optional headers to include in the request
        :param params: Optional parameters to include in the request
        :return: The JSON item response as a list if successful, or None if failed
        """
        if self._istokenexpired() and self.ServiceOAuth() is None: 
            self.lasterror = f'Token expired and failed to refresh token{" - " + self.lasterror if self.lasterror else ""}'
            return None

        if headers is None: 
            headers = {}
        headers[hwc.PARAM_AUTHORIZATION] = f'{hwc.PARAM_AUTHORIZATION_BEARER}{self.tokenauth}'
        
        print('GET URL:', url)
        print('GET Headers:', headers)
        print('GET Params:', params)

        resp = requests.get(url, headers=headers, params=params, timeout=hwc.HTTP_TIMEOUT)
        print('GET Resp:', resp)
        self.lasthttpresponse = resp.status_code
        print('resp.status_code: ', resp.status_code)
        if resp.status_code != hwc.HTTP_OK:
            self.lasterror = f"HTTP Error {resp.status_code}: {resp.text}"
            return None

        json = resp.json()
        print('GET JSON:', json)
        if hwc.JSON_STATUS not in json or hwc.JSON_CODE not in json or hwc.JSON_ITEMS not in json:
            self.lasterror = f"Invalid response structure: {json}"
            return None

        if hwc.JSON_ITEMS not in json : 
            self.lasterror = f"Invalid response structure: {json}"
            return None

        return json[hwc.JSON_ITEMS]


    def SetCredentials(self, id: str, password: str):
        """
        Set ANA HidroWeb credentials
        :param id: ANA HidroWeb ID
        :param password: ANA HidroWeb password
        """
        self.id = id
        self.password = password

    def ServiceOAuth(self) -> tuple | None: 
        """
        Service authentication method. Returns a tuple (token, tokenauth) if successful, or None if failed.
        :return: Tuple with three values: Token, Token Authentication and Expiry Date
        """
        # this is an unusual kind of service, so everything is done right here
        if not self._istokenexpired():
            return (self.token, self.tokenauth, self.tokenexpiry) 

        self.token = None
        self.tokenauth = None
        self.tokenexpiry = None

        url = f'{hwc.URL_BASE}{hwc.SERVICE_OAUTH}'
        headers = {hwc.PARAM_ID: self.id, hwc.PARAM_PASSWORD: self.password, hwc.PARAM_ACCEPT: hwc.PARAMVALUE_DEFAULTACCEPT}

        print('OAuth URL: ', url)
        print('OAuth HEADERS: ', headers)

        resp = requests.get(url=url, headers=headers, timeout=15)
        print('OAuth RESPONSE: ', resp)
        self.lasthttpresponse = resp.status_code
        if resp.status_code != hwc.HTTP_OK:
            self.lasterror = f"HTTP Error {resp.status_code}: {resp.text}"
            return None

        json = resp.json()
        print('OAuth JSON: ', json)
        if hwc.JSON_STATUS not in json or hwc.JSON_CODE not in json or hwc.JSON_ITEMS not in json:
            self.lasterror = f"Invalid response structure: {json}"
            return None

        if json[hwc.JSON_CODE] != hwc.HTTP_OK and json[hwc.JSON_STATUS] != hwc.JSON_STATUS_OK:
            self.lasterror = f"Cannot authenticate: {json[hwc.JSON_MESSAGE] if 'message' in json else 'Unknown error'}"
            return None

        if hwc.JSON_ITEMS not in json: 
            self.lasterror = f"Invalid response structure: {json}"
            return None

        items = json[hwc.JSON_ITEMS]
        if hwc.JSON_ITEMS_TOKEN not in items or hwc.JSON_ITEMS_TOKENAUTH not in items or hwc.JSON_ITEMS_EXPIRY not in items :
            self.lasterror = f"Invalid response structure: {json}"
            return None

        self.token = items[hwc.JSON_ITEMS_TOKEN]
        self.tokenauth = items[hwc.JSON_ITEMS_TOKENAUTH]
        self.tokenexpiry = items[hwc.JSON_ITEMS_EXPIRY]

        print('OAuth TUPLE: ', (self.token, self.tokenauth, self.tokenexpiry))

        self.lasterror = None
        self._saveoauthcache()
        return (self.token, self.tokenauth, self.tokenexpiry)


    def ServiceHidrosatSerieDados(self, stationid: str, filtertype: str, startdate: str, enddate: str, starttime: str | None = None, endtime: str | None = None) -> list | None: 
        """
        Virtual station series (HidroSat). Required Station ID and date period
        """
        if filtertype not in hwc.PARAMVALUE_VALIDFILTERS: 
            self.lasterror = f'Invalid filter type: {filtertype}'
            return None

        url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROSATSERIEDADOS}'
        params = {hwc.PARAM_STATIONID: stationid, hwc.PARAM_FILTERTYPE: filtertype, hwc.PARAM_STARTDATE: startdate, hwc.PARAM_ENDDATE: enddate}
        if starttime is not None: 
            params[hwc.PARAM_STARTTIME] = starttime
        if endtime is not None: 
            params[hwc.PARAM_ENDTIME] = endtime

        return self._gethidrowebitems(url=url, params=params)

    def ServiceHidrosatInventarioEstacoes(self, stationid: str | None = None, startdate: str | None = None, enddate: str | None = None) -> list | None: 
        """
        Virtual station inventory (HidroSat)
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

    def ServiceHidroUF(self, state: str | None = None, startdate: str | None = None, enddate: str | None = None) -> list | None: 
        """
        List states stored at HIDRO database
        :param state: state code with two characters
        :param startdate: Optional start date in 'yyyy-MM-dd' format to filter the results
        :param enddate: Optional end date in 'yyyy-MM-dd' format to filter the
        :return: Dictionary with the response items if successful, or None if failed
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


    def ServiceHidroSubBacia(self, subbasinid: int | None = None, startdate: str | None = None, enddate: str | None = None) -> list | None:
        url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROSUBBACIA}'
        params = {}
        if subbasinid is not None: 
            params[hwc.PARAM_SUBBASINID] = subbasinid
        if startdate is not None: 
            params[hwc.PARAM_UPDATESTARTDATE] = startdate
        if enddate is not None: 
            params[hwc.PARAM_UPDATEENDDATE] = enddate

        return self._gethidrowebitems(url=url, params=params)


    def ServiceHidroBacia(self, startdate: str, enddate: str, basinid: str | None = None) -> list | None  : 
        """
        List hidrographic basins
        """

        url = f'{hwc.URL_BASE}{hwc.SERVICE_HIDROBRACIA}'
        params = {hwc.PARAM_UPDATESTARTDATE: startdate, hwc.PARAM_UPDATEENDDATE: enddate}
        if basinid is not None:
            params[hwc.PARAM_BASINID] = basinid

        return self._gethidrowebitems(url, params)


    def ServiceHidroInventarioEstacoes(self, stationid: int | None = None, startdate: str | None = None, enddate: str | None = None, state: str | None = None, basinid: int | None = None) -> list | None : 
        """
        List stations inventory, required at least stationid, state or bassinid
        :param stationid: Optional station code to filter the results
        :param startdate: Optional start date in 'yyyy-MM-dd' format to filter the results
        :param enddate: Optional end date in 'yyyy-MM-dd' format to filter the
        :param state: Optional state code to filter the results
        :param basinid: Optional basin ID to filter the results
        :return: Dictionary with the response items if successful, or None if failed
        """
        if stationid is None and state is None and basinid is None :
            self.lasterror = 'At least one of stationid, state or basinid must be provided' 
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



if __name__ == '__main__' : 
    id = os.environ['HIDROWEBID']
    passwd = os.environ['HIDROWEBPASSWD']
    hidroweb = HidroWebWrapper(id, passwd, True)
    print(hidroweb.ServiceHidroUF())


