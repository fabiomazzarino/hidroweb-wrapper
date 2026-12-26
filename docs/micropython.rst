MicroPython (ESP-32) Guide
===========================

``hidroweb-wrapper`` runs on both **CPython** and **MicroPython** (tested by
simulation for ESP-32) using a single ``HidroWebWrapper`` class.

Deploying to the ESP-32
-----------------------

Copy the ``hidroweb_wrapper/`` package files to the device filesystem:

* ``hidroweb_wrapper/__init__.py``
* ``hidroweb_wrapper/HidroWebConsts.py``
* ``hidroweb_wrapper/HidroWebWrapper.py``

*(``HidroWebWrapper.pyi`` is only for CPython IDE/type-checker tooling and does
not need to be copied to the microcontroller.)*

Compiling to ``.mpy`` (Recommended for Low-RAM Boards)
------------------------------------------------------

Because ``HidroWebWrapper.py`` contains full Sphinx docstrings, compiling the
modules to bytecode with ``mpy-cross`` strips docstrings and reduces both flash
usage and peak RAM during import:

.. code-block:: bash

   pip install mpy-cross
   mpy-cross hidroweb_wrapper/__init__.py
   mpy-cross hidroweb_wrapper/HidroWebConsts.py
   mpy-cross hidroweb_wrapper/HidroWebWrapper.py

Upload the resulting ``.mpy`` files to ``/hidroweb_wrapper/`` on the ESP-32
(for example, with ``mpremote``):

.. code-block:: bash

   mpremote fs mkdir :hidroweb_wrapper
   mpremote fs cp hidroweb_wrapper/*.mpy :hidroweb_wrapper/

Important Runtime Notes
-----------------------

* **Sync the RTC with NTP:** MicroPython's RTC starts at ``2000-01-01`` until
  synchronized. Call ``ntptime.settime()`` after connecting to Wi-Fi so
  ``time.gmtime()`` returns accurate UTC time for OAuth token expiration checks.
* **Memory constraints:** On ESP-32 boards without PSRAM, prefer short query
  windows (such as ``HORA_1``, ``HORA_6``, or ``DIAS_2``) to avoid running out
  of memory while parsing JSON responses.
* **Automatic cleanup:** On MicroPython, the wrapper automatically calls
  ``resp.close()`` and ``gc.collect()`` after each HTTP request to prevent
  socket leaks and heap fragmentation.
* **Token caching:** Setting ``authcache=True`` persists the OAuth token to
  ``.oauthcache.json`` on flash using ``ujson``-compatible formatting.
* **Example script:** See ``examples/esp32_example.py`` in the repository for
  a complete Wi-Fi + NTP + telemetric query example.
