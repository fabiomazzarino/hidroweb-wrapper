# SPDX-FileCopyrightText: 2026 Fábio Augusto Mazzarino
# SPDX-License-Identifier: MIT
"""Example usage of hidroweb-wrapper on an ESP-32 running MicroPython.

Before running:
1. Copy the ``hidroweb_wrapper/`` directory (or compiled ``.mpy`` files) to
   the ESP-32 flash filesystem.
2. Fill in ``WIFI_SSID``, ``WIFI_PASSWORD``, ``HIDROWEB_ID``, and
   ``HIDROWEB_PASSWORD`` below (or load them from a separate config module).
"""

import time
import network  # type: ignore[import-not-found]
import ntptime  # type: ignore[import-not-found]

from hidroweb_wrapper import HidroWebConsts as hwc
from hidroweb_wrapper import HidroWebWrapper

WIFI_SSID = "YOUR_WIFI_SSID"
WIFI_PASSWORD = "YOUR_WIFI_PASSWORD"
HIDROWEB_ID = "YOUR_HIDROWEB_ID"
HIDROWEB_PASSWORD = "YOUR_HIDROWEB_PASSWORD"
STATION_ID = 62650000


def connect_wifi(ssid, password, timeout_s=20):
    """Connects to Wi-Fi in station mode and waits for an IP address."""
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if not wlan.isconnected():
        print("Connecting to Wi-Fi...")
        wlan.connect(ssid, password)
        start = time.time()
        while not wlan.isconnected():
            if time.time() - start > timeout_s:
                raise RuntimeError("Wi-Fi connection timed out")
            time.sleep(0.5)
    print("Connected:", wlan.ifconfig()[0])
    return wlan


def sync_clock():
    """Synchronizes the ESP-32 RTC via NTP so token expiry checks use UTC."""
    ntptime.settime()
    print("RTC synced (UTC):", time.gmtime())


def main():
    connect_wifi(WIFI_SSID, WIFI_PASSWORD)
    sync_clock()

    # Set authcache=True to persist the OAuth token to .oauthcache.json on flash
    client = HidroWebWrapper(
        id=HIDROWEB_ID,
        password=HIDROWEB_PASSWORD,
        authcache=True,
    )

    # Prefer short query windows (e.g., HORA_1 or HORA_6) on boards without PSRAM
    records = client.ServiceHidroinfoanaSerieTelemetricaAdotada(
        stationid=STATION_ID,
        filtertype=hwc.PARAMVALUE_FILTERTYPE_READDATE,
        timerange=hwc.PARAMVALUE_TIMERANGE_1HOUR,
    )

    if records is None:
        print("Error (", client.lasthttpresponse, "):", client.lasterror)
        return

    print("Received", len(records), "record(s).")
    if records:
        print("Latest:", records[-1])


if __name__ == "__main__":
    main()
