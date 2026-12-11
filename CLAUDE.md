# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

Custom Home Assistant integration for Honeywell Total Connect Comfort (TCC) thermostats. This is a fork of the official integration with improved error handling to prevent the daily "unavailable" failures.

- **Domain:** `my_honeywell` (display name "Honeywell TCC Resilient")
- **Minimum HA Version:** 2024.11.0 (declared in `hacs.json`, not `manifest.json`)
- **Scope:** US TCC thermostats (mytotalconnectcomfort.com) only; European evohome models are not supported
- **Platforms:** `climate`, `sensor` (see `PLATFORMS` in `const.py`)

## Architecture

### Three-Layer Retry Pattern

The integration implements retry logic at three levels:

1. **HTTP Layer** (`custom_components/my_honeywell/aiosomecomfort/__init__.py`): `_request_json_with_retry()` handles 401/403 (re-authenticate) and 500/502/503 (exponential backoff with base 2s)

2. **Coordinator Layer** (`custom_components/my_honeywell/__init__.py`): `MyHoneywellCoordinator._async_update_data()` tracks consecutive errors and returns stale data instead of marking devices unavailable immediately (fails only after 5 consecutive errors)

3. **Entity Layer** (`custom_components/my_honeywell/climate.py`): All set operations retry 3 times with exponential backoff

### Key Constants (`const.py`)

- `DOMAIN`: `my_honeywell`
- `DEFAULT_SCAN_INTERVAL`: `timedelta(seconds=30)`
- `DEFAULT_RETRY_COUNT`: 3
- `RETRY_BACKOFF_BASE`: 2 seconds (backoff is `2 ** attempt`)
- `DEFAULT_COOL_AWAY_TEMPERATURE`: 88°F / `DEFAULT_HEAT_AWAY_TEMPERATURE`: 61°F
- `PLATFORMS`: `["climate", "sensor"]`

Note: the climate entity defines its own retry count locally as `RETRY_ATTEMPTS = 3` in `climate.py` rather than importing `DEFAULT_RETRY_COUNT`.

### Key Components

- `aiosomecomfort/`: Forked API client library (GPL-3.0). The `AIOSomeComfort` class wraps all HTTP requests with retry logic. The exception hierarchy is defined **only** in `aiosomecomfort/exceptions.py` and re-exported by `aiosomecomfort/__init__.py` — never redefine exception classes inline (a past duplicate hierarchy meant `except` blocks silently missed exceptions raised by `device.py`).
- Raw `asyncio.TimeoutError` is not an `aiohttp.ClientError` subclass. Network errors are translated to the library's `ConnectionError` in `_convert_errors` and `_request_json_with_retry`, and `async_setup_entry` additionally catches raw `(asyncio.TimeoutError, aiohttp.ClientError)` and raises `ConfigEntryNotReady` — an uncaught exception during setup would permanently mark the config entry `setup_error` (no retry; this caused a 5-day outage in July 2026).
- `__init__.py`: Integration setup and `MyHoneywellCoordinator` (polls every 30s)
- `climate.py`: Climate entity using `CoordinatorEntity` pattern
- `sensor.py`: Temperature/humidity sensors
- `config_flow.py`: UI-based configuration flow with a reauth flow (`async_step_reauth` → `reauth_confirm`, re-prompts for password only) and an options flow for away temperatures (defaults: cool=88°F, heat=61°F). Away temps stored in `entry.options` and fall back to `entry.data` for backwards compatibility.
- `strings.json` and `translations/en.json`: identical copies — any config/options flow text change must be made in **both** files.

### Entity Structure

All entities use the `CoordinatorEntity` pattern and derive availability from coordinator data, not directly from device state:

- Unique IDs follow `{device_id}_{type}` (e.g. `{deviceid}_climate`, `{deviceid}_{type}_sensor`).
- Entities are grouped under one device via the `(DOMAIN, deviceid)` identifier in `device_info`.
- The coordinator tracks a per-device `available` flag separately from the device's own `is_alive` property, so transient API failures don't immediately flip entities unavailable (see the stale-data return in the coordinator layer above).

### Session Cookie Handling

Honeywell's `.ASPXAUTH_TRUEHOME` cookie has malformed expiration. The code clears the `expires` attribute after **every** response — this happens in three places in `aiosomecomfort/__init__.py` (`login()`, `_request_json()`, `_get_locations()`) to prevent aiohttp cookie parsing errors.

### Login Lockout Guard

The API client (`aiosomecomfort/__init__.py`) enforces a self-imposed lockout: after `MAX_LOGIN_ATTEMPTS` (3) logins return a null/empty auth cookie, it pushes `_next_login` out by `MIN_LOGIN_TIME` (10 minutes) and refuses to retry until then. This protects against hammering Honeywell's auth endpoint and tripping account lockouts — be aware of it when debugging auth failures (a "locked out" state is intentional, not a bug).

A null cookie raises `NullCookieError` (a `ConnectionError` subclass, retryable → `ConfigEntryNotReady`), **not** `AuthError` — it means Honeywell's site is down or throttling, not bad credentials. Only a real credential rejection (401 on login / failed verification) raises `AuthError` → `ConfigEntryAuthFailed` → reauth flow. This distinction matters: `ConfigEntryAuthFailed` has no auto-retry, and a transient null cookie at boot once left the entry dead until a manual reload (2026-07-18).

## Development Workflow

No build step, linters, or automated tests. Development is done by:

1. Make changes in `custom_components/my_honeywell/`
2. Copy to Home Assistant: `cp -r custom_components/my_honeywell /path/to/config/custom_components/`
3. Restart Home Assistant
4. Enable debug logging in `configuration.yaml`:
   ```yaml
   logger:
     logs:
       custom_components.my_honeywell: debug
       somecomfort: debug
   ```
5. Monitor logs in Home Assistant

**Version bumping:** Update `version` in `manifest.json` (the sole source of truth for the integration version)

**Distribution:** HACS custom repository (`https://github.com/TSJim/my-honeywell-ha`). Users must remove the official Honeywell integration before installing this one to avoid conflicts.

## Honeywell API

Base URL: `https://mytotalconnectcomfort.com`

| Endpoint | Purpose |
|----------|---------|
| `/portal` | Login (POST) |
| `/portal/Location/GetLocationListData/` | List locations |
| `/portal/Device/CheckDataSession/{id}` | Get device state |
| `/portal/Device/SubmitControlScreenChanges` | Set thermostat |

Rate limit: ~12 requests/hour per device. Default 30s polling is safe for 1-2 thermostats.

## Upstream Sources

- Official HA integration: `home-assistant/core/homeassistant/components/honeywell`
- Original library: `mkmer/AIOSomecomfort`

## Licensing

- HA integration code: Apache 2.0
- aiosomecomfort library: GPL-3.0

## Deviations from the baseline

- **Progress DB and private notes are not committed** (2026-12-10, Jim's decision). This repository is public (HACS distribution), so `.claude/progress.db`, `docs/private/` and `household/` are git-ignored and live only in the synced project folder. The baseline's "commit the project DB" rule does not apply here. Tradeoff: task history is not in git; it travels by SyncThing only. Versions of the DB up to 2026-07-18 remain in the public history.
