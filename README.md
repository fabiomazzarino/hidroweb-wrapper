# hidroweb-wrapper

![Version](https://img.shields.io/badge/version-0.1.1-blue.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)
[![Documentation Status](https://readthedocs.org/projects/hidroweb-wrapper/badge/?version=latest)](https://hidroweb-wrapper.readthedocs.io/en/latest/?badge=latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A lightweight, synchronous Python wrapper for the **ANA HidroWeb REST API** (`https://www.ana.gov.br/hidrowebservice`).

---

## About HidroWeb (Overview)

**HidroWeb** is the hydrological data portal of **SNIRH** (*Sistema Nacional de Informações sobre Recursos Hídricos*), maintained by Brazil's National Water and Sanitation Agency (**ANA** — *Agência Nacional de Águas e Saneamento Básico*).

It centralizes historical and near-real-time hydrological and hydrometeorological data collected across Brazil, including:

* **Conventional Stations:** Manual daily or periodic observations of rainfall (*chuva*), water level (*cotas*), river discharge (*vazão*), water quality, and sediment transport.
* **Telemetric Stations:** Automated sensor readings transmitted at high frequency (intervals from 5 minutes to 30 days) for rainfall, water level, and flow rate.
* **Virtual Satellite Stations (HidroSat):** Satellite-derived altimetry and hydrological time series.
* **Reference Catalogs:** Metadata for monitoring stations, rivers, hydrographic basins/sub-basins, municipalities, states, and operating entities.

---

## Key Features

* **Full API Coverage:** Wraps all **21 endpoints** defined in the ANA HidroWeb OpenAPI 3.0 specification.
* **Automatic OAuth2 Lifecycle:** Handles token acquisition, expiration checks (with a 60-second safety margin), and transparent renewal before requests.
* **Optional Local Token Cache:** Persists OAuth tokens to disk (`.oauthcache.json`) to avoid unnecessary authentication round-trips across script executions.
* **Client-Side Validation:** Validates date filter types, telemetric time ranges, state abbreviations, and required parameter combinations before sending HTTP requests.
* **Minimal Footprint:** Built with standard library modules and `requests`, designed for easy portability to embedded environments such as MicroPython.

---

## Requirements & Installation

* **Python:** `>= 3.10` (tested on Python 3.10, 3.11, 3.12, and 3.13)
* **Dependencies:** `requests >= 2.28.0`

### From PyPI

```bash
pip install hidroweb-wrapper
```

### From Source (Development)

```bash
git clone [https://github.com/fabiomazzarino/hidroweb-wrapper.git](https://github.com/fabiomazzarino/hidroweb-wrapper.git)
cd hidroweb-wrapper
pip install -e .
```

### API Credentials

To query the API, you need valid **ANA HidroWeb credentials** (`Identificador` and `Senha`), which can be requested on the [HidroWeb Portal](https://www.snirh.gov.br/hidroweb).

---

## Quick Start

```python
import os
from hidroweb_wrapper import HidroWebWrapper, HidroWebConsts as hwc

# Initialize the client (authcache=True persists OAuth tokens to .oauthcache.json)
client = HidroWebWrapper(
    id=os.environ["HIDROWEBID"],
    password=os.environ["HIDROWEBPASSWD"],
    authcache=True,
)

# 1. Query station inventory for São Paulo (SP)
stations = client.ServiceHidroInventarioEstacoes(state="SP")
if stations is None:
    print(f"Error ({client.lasthttpresponse}): {client.lasterror}")
else:
    print(f"Found {len(stations)} stations in SP.")

# 2. Fetch adopted telemetric data (last 24 hours) for a specific station
telemetric_data = client.ServiceHidroinfoanaSerieTelemetricaAdotada(
    stationid=12345678,
    filtertype="DATA_LEITURA",
    timerange="HORA_24",
)

# 3. Fetch conventional rainfall series (up to 366 days per request)
rainfall_data = client.ServiceHidroSerieChuva(
    stationid=12345678,
    filtertype="DATA_LEITURA",
    startdate="2025-01-01",
    enddate="2025-01-31",
)
```

---

## Architecture & Usage Guide

### 1. Authentication & Token Caching

You do not need to call `ServiceOAuth()` manually before querying data. Every data method checks token validity and refreshes the bearer token automatically whenever it is missing or within **60 seconds** (`HidroWebConsts.AUTH_TOKENMARGIN`) of expiration.

* **`authcache=False` (default):** Tokens are kept strictly in memory for the lifetime of the `HidroWebWrapper` instance.
* **`authcache=True`:** Tokens are loaded from `.oauthcache.json` on initialization and updated on disk whenever a new token is issued. *(Ensure `.oauthcache.json` is listed in your `.gitignore`.)*

### 2. Error Handling Convention

All `Service*` methods return a `list` of records (or a 3-element `tuple` in `ServiceOAuth()`) on success, and **`None`** on failure. Whenever a call returns `None`, inspect:

* `client.lasthttpresponse` (`int | None`): The HTTP status code returned by the server (or `None` if client-side validation failed before sending the request).
* `client.lasterror` (`str | None`): A human-readable description of the validation, network, HTTP, or JSON schema error.

```python
records = client.ServiceHidroSerieVazao(
    stationid=12345678,
    filtertype="DATA_LEITURA",
    startdate="2025-01-01",
    enddate="2025-06-30",
)

if records is None:
    print("Request failed:", client.lasterror)
    print("HTTP status:", client.lasthttpresponse)
```

### 3. Using `HidroWebConsts`

`HidroWebConsts` exposes all endpoint paths, parameter names, allowed enum values, and HTTP status groups so you can avoid hardcoding strings:

```python
from hidroweb_wrapper import HidroWebConsts as hwc

print(hwc.PARAMVALUE_VALIDFILTERS)  # ['DATA_LEITURA', 'DATA_ULTIMA_ATUALIZACAO']
print(hwc.PARAMVALUE_TIMERANGES)    # ['MINUTO_5', ..., 'HORA_24', ..., 'DIAS_30']
print(hwc.PARAMVALUE_VALIDSTATES)     # ['AC', 'AL', ..., 'TO']
```

---

## API Reference (All 21 Services)

### Authentication & Permissions

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `ServiceOAuth()` | `/EstacoesTelemetricas/OAUth/v1` | Authenticates using `id` and `password` headers and returns `(token, tokenauth, tokenexpiry)`. |
| `ServiceOAuthPermissoes(accesstoken, clientid)` | `/EstacoesTelemetricas/OAUthPermissoes/v1` | Retrieves permissions associated with an SSO access token and client ID. |

### Telemetric Stations (Max 30 Days per Request)

Require `stationid` (`int`), `filtertype` (`DATA_LEITURA` or `DATA_ULTIMA_ATUALIZACAO`), `timerange` (e.g., `MINUTO_15`, `HORA_1`, `DIAS_7`, `DIAS_30`), and optional `searchdate` (`yyyy-MM-dd`).

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `ServiceHidroinfoanaSerieTelemetricaAdotada(...)` | `/EstacoesTelemetricas/HidroinfoanaSerieTelemetricaAdotada/v1` | Adopted telemetric series (rainfall, water level, and flow rate). |
| `ServiceHidroinfoanaSerieTelemetricaDetalhada(...)` | `/EstacoesTelemetricas/HidroinfoanaSerieTelemetricaDetalhada/v1` | Detailed telemetric series containing both adopted and raw sensor readings. |

### Conventional Stations (Max 366 Days per Request)

Require `stationid` (`int`), `filtertype` (except `ServiceHidroSerieCurvaDescarga`), `startdate` (`yyyy-MM-dd`), `enddate` (`yyyy-MM-dd`), and optional `starttime` / `endtime` (`HH:mm:ss`).

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `ServiceHidroSerieChuva(...)` | `/EstacoesTelemetricas/HidroSerieChuva/v1` | Conventional rainfall time series. |
| `ServiceHidroSerieCotas(...)` | `/EstacoesTelemetricas/HidroSerieCotas/v1` | Conventional water level (*cotas*) time series. |
| `ServiceHidroSerieVazao(...)` | `/EstacoesTelemetricas/HidroSerieVazao/v1` | Conventional river discharge (*vazão*) time series. |
| `ServiceHidroSerieResumoDescarga(...)` | `/EstacoesTelemetricas/HidroSerieResumoDescarga/v1` | Liquid discharge summary measurements. |
| `ServiceHidroSerieCurvaDescarga(...)` | `/EstacoesTelemetricas/HidroSerieCurvaDescarga/v1` | Rating curve (*curva de descarga*) series *(does not take `filtertype`)*. |
| `ServiceHidroSerieQA(...)` | `/EstacoesTelemetricas/HidroSerieQA/v1` | Water quality (*qualidade de água*) time series. |
| `ServiceHidroSerieSedimentos(...)` | `/EstacoesTelemetricas/HidroSerieSedimentos/v1` | Sediment concentration and discharge time series. |
| `ServiceHidroSeriePerfilTransversal(...)` | `/EstacoesTelemetricas/HidroSeriePerfilTransversal/v1` | Cross-sectional river profile measurements. |
| `ServiceHidroSerieGranulometria(...)` | `/EstacoesTelemetricas/HidroSerieGranulometria/v1` | Bed material granulometry series. |

### Virtual Satellite Stations — HidroSat

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `ServiceHidrosatInventarioEstacoes(...)` | `/EstacoesTelemetricas/HidrosatInventarioEstacoes/v1` | Lists virtual satellite stations (`stationid` as `str`, optional update date filters). |
| `ServiceHidrosatSerieDados(...)` | `/EstacoesTelemetricas/HidrosatSerieDados/v1` | Retrieves satellite altimetry/data series (`stationid` as `str`, max 366 days). |

### Reference Catalogs & Inventories

All catalog methods accept optional `startdate` and `enddate` (`yyyy-MM-dd`) to filter by last update date.

| Method | Endpoint | Filter Parameters | Description |
| :--- | :--- | :--- | :--- |
| `ServiceHidroInventarioEstacoes(...)` | `/EstacoesTelemetricas/HidroInventarioEstacoes/v1` | `stationid`, `state`, `basinid` *(at least one required)* | Full station inventory in the HIDRO database. |
| `ServiceHidroBacia(...)` | `/EstacoesTelemetricas/HidroBacia/v1` | `basinid` (`int`, optional) | Hydrographic basins catalog. |
| `ServiceHidroSubBacia(...)` | `/EstacoesTelemetricas/HidroSubBacia/v1` | `subbasinid` (`int`, optional) | Hydrographic sub-basins catalog. |
| `ServiceHidroRio(...)` | `/EstacoesTelemetricas/HidroRio/v1` | `riverid` (`int`, optional) | Rivers and water bodies catalog. |
| `ServiceHidroMunicipio(...)` | `/EstacoesTelemetricas/HidroMunicipio/v1` | `cityid` (`int`, optional) | Municipalities catalog *(uses internal HIDRO codes, not IBGE)*. |
| `ServiceHidroUF(...)` | `/EstacoesTelemetricas/HidroUF/v1` | `ufid` (`int`, optional) | Brazilian states (*Unidades Federativas*) catalog. |
| `ServiceHidroEntidade(...)` | `/EstacoesTelemetricas/HidroEntidade/v1` | `entityid` (`int`, optional) | Responsible and operating organizations catalog. |

---

## ToDo

Planned roadmap and upcoming improvements for the library:

- [ ] **Asynchronous client class:** Implement an `AsyncHidroWebWrapper` (using `httpx` or `aiohttp`) to support concurrent, non-blocking batch queries across multiple monitoring stations.
- [ ] **MicroPython support:** Add compatibility layer for `urequests` and lightweight JSON/datetime handling so the wrapper can run directly on microcontrollers such as the ESP32.
- [ ] **Configurable cache backend:** Allow customizing the token cache file path, TTL behavior, or plugging in custom cache backends (e.g., in-memory, custom file path, or flash storage on embedded devices).

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](https://github.com/fabiomazzarino/hidroweb-wrapper/blob/main/LICENSE) file for details.