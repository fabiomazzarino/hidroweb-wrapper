# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Constants and endpoint definitions for the ANA HidroWeb API.

This module centralizes base URLs, header and query parameter names, valid
filter values, OAuth configuration, service paths, JSON response keys, and
HTTP status codes used across the ``hidroweb_wrapper`` package.
"""


class HidroWebConsts:
    """Container for all static constants used by the HidroWeb API client.

    All attributes are defined as class-level constants to ensure zero
    instantiation overhead and direct compatibility with MicroPython.
    """

    # Base URL
    URL_BASE = 'https://www.ana.gov.br/hidrowebservice'

    # Request Headers and Query Parameter Keys
    PARAM_ID = 'Identificador'
    PARAM_PASSWORD = 'Senha'
    PARAM_ACCESSTOKEN = 'accesstoken'
    PARAM_CLIENTID = 'clientid'
    PARAM_ACCEPT = 'Accept'
    PARAM_AUTHORIZATION = 'Authorization'
    PARAM_AUTHORIZATION_BEARER = 'Bearer '

    PARAM_BASINID = 'Código da Bacia'
    PARAM_CITYID = 'Código do Município'
    PARAM_ENDDATE = 'Data Final (yyyy-MM-dd)'
    PARAM_ENDTIME = 'Horário Final (23:59:59)'
    PARAM_ENTITYID = 'Código da Entidade'
    PARAM_FILTERTYPE = 'Tipo Filtro Data'
    PARAM_RIVERID = 'Código do Rio'
    PARAM_SEARCHDATE = 'Data de Busca (yyyy-MM-dd)'
    PARAM_STARTDATE = 'Data Inicial (yyyy-MM-dd)'
    PARAM_STARTTIME = 'Horário Inicial (00:00:00)'
    PARAM_STATE = 'Unidade Federativa'
    PARAM_STATIONID = 'Código da Estação'
    PARAM_SUBBASINID = 'Código da Sub-Bacia'
    PARAM_TIMERANGE = 'Range Intervalo de busca'
    PARAM_UFID = 'Código da UF'
    PARAM_UPDATEENDDATE = 'Data Atualização Final (yyyy-MM-dd)'
    PARAM_UPDATESTARTDATE = 'Data Atualização Inicial (yyyy-MM-dd)'

    # Allowed Parameter Values
    PARAMVALUE_DEFAULTACCEPT = 'application/json'
    PARAMVALUE_VALIDFILTERS = ['DATA_LEITURA', 'DATA_ULTIMA_ATUALIZACAO']
    PARAMVALUE_VALIDSTATES = [
        'AC', 'AL', 'AM', 'AP',
        'BA', 'CE', 'DF', 'ES',
        'GO', 'MA', 'MG', 'MS', 'MT',
        'PA', 'PB', 'PE', 'PI', 'PR',
        'RJ', 'RN', 'RO', 'RR', 'RS',
        'SC', 'SE', 'SP', 'TO',
    ]
    PARAMVALUE_TIMERANGES = [
        'MINUTO_5', 'MINUTO_10', 'MINUTO_15', 'MINUTO_30',
        'HORA_1', 'HORA_2', 'HORA_3', 'HORA_4', 'HORA_5', 'HORA_6',
        'HORA_7', 'HORA_8', 'HORA_9', 'HORA_10', 'HORA_11', 'HORA_12',
        'HORA_13', 'HORA_14', 'HORA_15', 'HORA_16', 'HORA_17', 'HORA_18',
        'HORA_19', 'HORA_20', 'HORA_21', 'HORA_22', 'HORA_23', 'HORA_24',
        'DIAS_2', 'DIAS_7', 'DIAS_14', 'DIAS_21', 'DIAS_30',
    ]

    # OAuth Authentication Settings
    AUTH_PREFIX = 'Bearer'
    AUTH_TOKENMARGIN = 60

    # API Service Endpoints (21 endpoints from ANA OpenAPI specification)
    SERVICE_OAUTHPERMISSOES = '/EstacoesTelemetricas/OAUthPermissoes/v1'
    SERVICE_OAUTH = '/EstacoesTelemetricas/OAUth/v1'
    SERVICE_HIDROSATSERIEDADOS = '/EstacoesTelemetricas/HidrosatSerieDados/v1'
    SERVICE_HIDROSATINVENTARIOESTACOES = '/EstacoesTelemetricas/HidrosatInventarioEstacoes/v1'
    SERVICE_HIDROINFOANASERIETELEMETRIADETALHADA = '/EstacoesTelemetricas/HidroinfoanaSerieTelemetricaDetalhada/v1'
    SERVICE_HIDROINFOANASERIETELEMETRIAADOTADA = '/EstacoesTelemetricas/HidroinfoanaSerieTelemetricaAdotada/v1'
    SERVICE_HIDROUF = '/EstacoesTelemetricas/HidroUF/v1'
    SERVICE_HIDROSUBBACIA = '/EstacoesTelemetricas/HidroSubBacia/v1'
    SERVICE_HIDROSERIEVAZAO = '/EstacoesTelemetricas/HidroSerieVazao/v1'
    SERVICE_HIDROSERIESEDIMENTOS = '/EstacoesTelemetricas/HidroSerieSedimentos/v1'
    SERVICE_HIDROSERIERESUMODESCARGA = '/EstacoesTelemetricas/HidroSerieResumoDescarga/v1'
    SERVICE_HIDROSERIEQA = '/EstacoesTelemetricas/HidroSerieQA/v1'
    SERVICE_HIDROSERIEPERFILTRANSVERSAL = '/EstacoesTelemetricas/HidroSeriePerfilTransversal/v1'
    SERVICE_HIDROSERIEGRANULOMETRIA = '/EstacoesTelemetricas/HidroSerieGranulometria/v1'
    SERVICE_HIDROSERIECURVADESCARGA = '/EstacoesTelemetricas/HidroSerieCurvaDescarga/v1'
    SERVICE_HIDROSERIECOTAS = '/EstacoesTelemetricas/HidroSerieCotas/v1'
    SERVICE_HIDROSERIECHUVA = '/EstacoesTelemetricas/HidroSerieChuva/v1'
    SERVICE_HIDRORIO = '/EstacoesTelemetricas/HidroRio/v1'
    SERVICE_HIDROMUNICIPIO = '/EstacoesTelemetricas/HidroMunicipio/v1'
    SERVICE_HIDROINVENTARIOESTACOES = '/EstacoesTelemetricas/HidroInventarioEstacoes/v1'
    SERVICE_HIDROENTIDADE = '/EstacoesTelemetricas/HidroEntidade/v1'
    SERVICE_HIDROBACIA = '/EstacoesTelemetricas/HidroBacia/v1'

    # JSON Response Keys
    JSON_STATUS = 'status'
    JSON_CODE = 'code'
    JSON_MESSAGE = 'message'
    JSON_ITEMS = 'items'
    JSON_ITEMS_TOKEN = 'token'
    JSON_ITEMS_TOKENAUTH = 'tokenautenticacao'
    JSON_ITEMS_EXPIRY = 'validade'

    # Expected JSON Values
    JSON_STATUS_OK = 'OK'

    # HTTP Client Configuration
    HTTP_TIMEOUT = 30

    # HTTP Status Codes - Success (2xx)
    HTTP_OK = 200
    HTTP_CREATED = 201
    HTTP_ACCEPTED = 202
    HTTP_NOCONTENT = 204
    HTTP_SUCCESSES = [HTTP_OK, HTTP_CREATED, HTTP_ACCEPTED, HTTP_NOCONTENT]

    # HTTP Status Codes - Redirection (3xx)
    HTTP_MOVED = 301
    HTTP_FOUND = 302
    HTTP_NOTMODIFIED = 304
    HTTP_REDIRECTS = [HTTP_MOVED, HTTP_FOUND, HTTP_NOTMODIFIED]

    # HTTP Status Codes - Client Errors (4xx)
    HTTP_BADREQUEST = 400
    HTTP_UNAUTHORIZED = 401
    HTTP_FORBIDDEN = 403
    HTTP_NOTFOUND = 404
    HTTP_NOTALLOWED = 405
    HTTP_REQUESTTIMEOUT = 408
    HTTP_CONFLICT = 409
    HTTP_UNPROCESSABLE = 422
    HTTP_TOOMANYRQST = 429
    HTTP_CLIENTERRORS = [
        HTTP_BADREQUEST,
        HTTP_UNAUTHORIZED,
        HTTP_FORBIDDEN,
        HTTP_NOTFOUND,
        HTTP_NOTALLOWED,
        HTTP_REQUESTTIMEOUT,
        HTTP_CONFLICT,
        HTTP_UNPROCESSABLE,
        HTTP_TOOMANYRQST,
    ]

    # HTTP Status Codes - Server Errors (5xx)
    HTTP_INTERNALSERVERERROR = 500
    HTTP_NOTIMPLEMENTED = 501
    HTTP_BADGATEWAY = 502
    HTTP_UNAVAILABLE = 503
    HTTP_GATEWAYTIMEOUT = 504
    HTTP_SERVERERRORS = [
        HTTP_INTERNALSERVERERROR,
        HTTP_NOTIMPLEMENTED,
        HTTP_BADGATEWAY,
        HTTP_UNAVAILABLE,
        HTTP_GATEWAYTIMEOUT,
    ]
    