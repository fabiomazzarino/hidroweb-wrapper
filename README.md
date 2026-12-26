# hidroweb-wrapper

![Version](https://img.shields.io/badge/version-0.1.3-blue.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)
![MicroPython](https://img.shields.io/badge/MicroPython-ESP32-green.svg)
[![Documentation Status](https://readthedocs.org/projects/hidroweb-wrapper/badge/?version=latest)](https://hidroweb-wrapper.readthedocs.io/en/latest/?badge=latest)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A lightweight, synchronous Python wrapper for the **ANA HidroWeb REST API** (`https://www.ana.gov.br/hidrowebservice`), compatible with both **CPython** and **MicroPython (ESP-32)**.

Full API reference, parameters, architecture notes, and examples are available on **[Read the Docs](https://hidroweb-wrapper.readthedocs.io)**.

---

## Key Features

* **Full API Coverage:** Wraps all **21 endpoints** defined in the ANA HidroWeb OpenAPI 3.0 specification (telemetry, conventional series, HidroSat virtual stations, and reference catalogs).
* **Automatic OAuth2 Lifecycle:** Handles token acquisition, expiration checks (60-second safety margin), and transparent renewal with optional local caching (`.oauthcache.json`).
* **Client-Side Validation:** Validates filter types, telemetric time ranges, and required parameters before issuing HTTP requests.
* **MicroPython / ESP-32 Ready:** Built-in compatibility layer for `urequests`/`ujson`, pure-UTC timestamp parsing (`time.gmtime()`), UTF-8 query encoding, and explicit socket cleanup (`resp.close()` + `gc.collect()`).

---

## Installation

### CPython (`>= 3.10`)

```bash
pip install hidroweb-wrapper
```

Or install from source:

```bash
git clone https://github.com/fabiomazzarino/hidroweb-wrapper.git
cd hidroweb-wrapper
pip install -e .
```

### MicroPython (ESP-32)

Copy the `hidroweb_wrapper/` directory (`__init__.py`, `HidroWebConsts.py`, `HidroWebWrapper.py`)—or pre-compiled `.mpy` files generated with `mpy-cross`—to the device filesystem. Make sure the RTC is synced via NTP (e.g., `ntptime.settime()`) after connecting to Wi-Fi so OAuth token expiration checks use accurate UTC time. See [`examples/esp32_example.py`](examples/esp32_example.py) and the [MicroPython guide](https://hidroweb-wrapper.readthedocs.io/en/latest/micropython.html) for details.

### API Credentials

Request your `Identificador` and `Senha` on the [ANA HidroWeb Portal](https://www.snirh.gov.br/hidroweb).

---

## Quick Start

```python
import os
from hidroweb_wrapper import HidroWebWrapper, HidroWebConsts as hwc

client = HidroWebWrapper(
    id=os.environ["HIDROWEBID"],
    password=os.environ["HIDROWEBPASSWD"],
    authcache=True,
)

# Query adopted telemetric data (last 24 hours)
data = client.ServiceHidroinfoanaSerieTelemetricaAdotada(
    stationid=12345678,
    filtertype=hwc.PARAMVALUE_FILTERTYPE_READDATE,
    timerange=hwc.PARAMVALUE_TIMERANGE_24HOUR,
)

if data is None:
    print(f"Error ({client.lasthttpresponse}): {client.lasterror}")
else:
    print(f"Received {len(data)} records.")
```

---

## Documentation

Complete reference documentation—including all service methods, authentication/caching behavior, error handling conventions, and constants—is hosted on Read the Docs:

**[https://hidroweb-wrapper.readthedocs.io](https://hidroweb-wrapper.readthedocs.io)**

---

## Roadmap

- [x] **MicroPython / ESP-32 support:** Compatibility layer for `urequests`/`ujson`, UTC timestamp parsing, manual URL encoding, and socket/memory cleanup.
- [ ] **Asynchronous client class:** `AsyncHidroWebWrapper` (`httpx` / `aiohttp`) for concurrent batch queries.
- [ ] **Configurable cache backend:** Customizable token cache path, TTL behavior, and pluggable storage backends.

---

## License

This project is licensed under the **MIT License** — see the [LICENSE](https://github.com/fabiomazzarino/hidroweb-wrapper/blob/main/LICENSE) file for details.
