ToDo
====

Planned roadmap and upcoming improvements for ``hidroweb-wrapper``:

* **Asynchronous client class:** Implement an ``AsyncHidroWebWrapper`` (using ``httpx`` or ``aiohttp``) to support concurrent, non-blocking batch queries across multiple monitoring stations.
* **MicroPython support:** Add compatibility layer for ``urequests`` and lightweight JSON/datetime handling so the wrapper can run directly on microcontrollers such as the ESP32.
* **Configurable cache backend:** Allow customizing the token cache file path, TTL behavior, or plugging in custom cache backends (e.g., in-memory, custom file path, or flash storage on embedded devices).