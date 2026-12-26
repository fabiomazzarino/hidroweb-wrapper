# Changelog

All notable changes to `hidroweb-wrapper` are documented in this file.

The project is currently in **Alpha (`0.1.x`)**. Backwards compatibility is not guaranteed until `1.0.0`.

## [0.1.3] - 2026-12-26

### Added
- **MicroPython / ESP-32 compatibility** in `HidroWebWrapper`:
  - Automatic runtime detection (`sys.implementation.name == 'micropython'`) with conditional imports for `requests`/`urequests` and `json`/`ujson`.
  - Pure-UTC integer timestamp parsing (`time.gmtime()` + Howard Hinnant calendar math) independent of interpreter epoch (1970 vs. 2000) and local timezone.
  - Manual UTF-8 query parameter encoding (`_urlquote`, `_build_url`) and `timeout=` fallback for older `urequests` firmware.
  - Guaranteed socket cleanup (`resp.close()`) and `gc.collect()` after HTTP requests on MicroPython.
  - `ujson`- and MicroPython `open()`-compatible `.oauthcache.json` persistence with recovery from corrupted JSON.
- **Type stub** (`hidroweb_wrapper/HidroWebWrapper.pyi`) for full CPython IDE/type-checker support without impacting MicroPython.
- **Local date/time and 366-day span validation** across conventional, HidroSat, rating curve, telemetric (`searchdate`), and catalog endpoints.
- **Automatic single retry on HTTP 401** after clearing and refreshing the OAuth token.
- **ESP-32 example and documentation:** `examples/esp32_example.py` and `docs/micropython.rst` (including `mpy-cross` instructions).
- **GitHub Actions CI workflow** (`.github/workflows/ci.yml`) running `pytest` and package build checks.
- New test suites: `tests/test_micropython_compat.py` and `tests/test_resilience.py`.

### Changed
- Package maturity classifier updated from **Beta** to **Alpha** (`Development Status :: 3 - Alpha`).
- Streamlined `README.md` with links to full documentation on Read the Docs.
- Converted constant collections in `HidroWebConsts` from `list` to immutable `tuple` (lower RAM overhead on ESP-32).
- `HidroWebWrapper._gethidrowebitems` no longer mutates caller-supplied `headers` dicts.
- Renamed `tests/packate_test.py` to `tests/test_package.py`.
- Updated Python classifiers in `pyproject.toml` to include `3.14` and `3.15`.

### Fixed
- Reset `lasthttpresponse` to `None` on client-side validation errors (previously could retain a stale `200`).
- Changed `ServiceOAuth` JSON status validation from `and` to `or` so partial error payloads are rejected.
- Fixed duplicate `PARAMVALUE_TIMERANGE_9HOUR` definition overwriting `'HORA_9'` with `'HORA_10'` (now `PARAMVALUE_TIMERANGE_10HOUR`).
- Fixed typo `PARAMVLAUE_TIMERANGE_23HOUR` -> `PARAMVALUE_TIMERANGE_23HOUR`.
- Restored `PARAMVALUE_VALIDSTATES` and client-side `state` validation in `ServiceHidroInventarioEstacoes`.

## [0.1.2] - 2026-12-12

### Changed
- Bumped package version and aligned documentation for PyPI and Read the Docs.
- Added automated unit test suite and Sphinx documentation.
