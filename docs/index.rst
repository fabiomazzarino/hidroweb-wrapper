hidroweb-wrapper
================

A lightweight, synchronous Python wrapper for the **ANA HidroWeb REST API** (``https://www.ana.gov.br/hidrowebservice``).

.. toctree::
   :maxdepth: 2
   :caption: Contents

   api/index
   micropython
   todo
   license

About HidroWeb (Overview)
-------------------------

**HidroWeb** is the hydrological data portal of **SNIRH** (*Sistema Nacional de Informações sobre Recursos Hídricos*), maintained by Brazil's National Water and Sanitation Agency (**ANA** — *Agência Nacional de Águas e Saneamento Básico*).

It centralizes historical and near-real-time hydrological and hydrometeorological data collected across Brazil, including:

* **Conventional Stations:** Manual daily or periodic observations of rainfall (*chuva*), water level (*cotas*), river discharge (*vazão*), water quality, and sediment transport.
* **Telemetric Stations:** Automated sensor readings transmitted at high frequency (intervals from 5 minutes to 30 days) for rainfall, water level, and flow rate.
* **Virtual Satellite Stations (HidroSat):** Satellite-derived altimetry and hydrological time series.
* **Reference Catalogs:** Metadata for monitoring stations, rivers, hydrographic basins/sub-basins, municipalities, states, and operating entities.

Key Features
------------

* **Complete API Coverage:** Wraps the endpoints defined in the ANA HidroWeb OpenAPI 3.0 specification.
* **Automatic OAuth2 Lifecycle:** Handles token acquisition, expiration checks (with a 60-second safety margin), and transparent renewal before requests.
* **Optional Local Token Cache:** Persists OAuth tokens to disk (``.oauthcache.json``) to avoid unnecessary authentication round-trips across script executions.
* **Client-Side Validation:** Validates date filter types, telemetric time ranges, state abbreviations, and required parameter combinations before sending HTTP requests.
* **Minimal Footprint:** Built with standard library modules and ``requests``, designed for easy portability to embedded environments such as MicroPython.

Requirements & Installation
---------------------------

* **Python:** ``>= 3.10`` (tested on Python 3.10, 3.11, 3.12, and 3.13)
* **Dependencies:** ``requests >= 2.28.0``

From PyPI
~~~~~~~~~

.. code-block:: bash

   pip install hidroweb-wrapper

From Source (Development)
~~~~~~~~~~~~~~~~~~~~~~~~~

.. code-block:: bash

   git clone https://github.com/fabiomazzarino/hidroweb-wrapper.git
   cd hidroweb-wrapper
   pip install -e .

MicroPython (ESP-32)
~~~~~~~~~~~~~~~~~~~~

Copy the ``hidroweb_wrapper/`` directory (or pre-compiled ``.mpy`` files via
``mpy-cross``) to the device filesystem, sync the RTC via NTP
(``ntptime.settime()``), and prefer shorter query windows on boards without
PSRAM. See :doc:`micropython` for the full deployment guide and
``examples/esp32_example.py``.

API Credentials
~~~~~~~~~~~~~~~

To query the API, you need valid **ANA HidroWeb credentials** (``Identificador`` and ``Senha``), which can be requested on the `HidroWeb Portal <https://www.snirh.gov.br/hidroweb>`_.

Quick Start
-----------

.. code-block:: python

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

Architecture & Usage Guide
--------------------------

Authentication & Token Caching
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

You do not need to call ``ServiceOAuth()`` manually before querying data. Every data method checks token validity and refreshes the bearer token automatically whenever it is missing or within **60 seconds** (``HidroWebConsts.AUTH_TOKENMARGIN``) of expiration.

* **``authcache=False`` (default):** Tokens are kept strictly in memory for the lifetime of the ``HidroWebWrapper`` instance.
* **``authcache=True``:** Tokens are loaded from ``.oauthcache.json`` on initialization and updated on disk whenever a new token is issued. *(Ensure ``.oauthcache.json`` is listed in your ``.gitignore``.)*

Error Handling Convention
~~~~~~~~~~~~~~~~~~~~~~~~~

All ``Service*`` methods return a ``list`` of records (or a 3-element ``tuple`` in ``ServiceOAuth()``) on success, and **``None``** on failure. Whenever a call returns ``None``, inspect:

* ``client.lasthttpresponse`` (``int | None``): The HTTP status code returned by the server (or ``None`` if client-side validation failed before sending the request).
* ``client.lasterror`` (``str | None``): A human-readable description of the validation, network, HTTP, or JSON schema error.

Using ``HidroWebConsts``
~~~~~~~~~~~~~~~~~~~~~~~~

``HidroWebConsts`` exposes all endpoint paths, parameter names, allowed enum values, and HTTP status groups so you can avoid hardcoding strings:

.. code-block:: python

   from hidroweb_wrapper import HidroWebConsts as hwc

   print(hwc.PARAMVALUE_VALIDFILTERS)      # ['DATA_LEITURA', 'DATA_ULTIMA_ATUALIZACAO']
   print(hwc.PARAMVALUE_VALIDTIMERANGES)   # ['MINUTO_5', ..., 'HORA_24', ..., 'DIAS_30']
   print(hwc.PARAMVALUE_VALIDSTATES)       # ['AC', 'AL', ..., 'TO']