# Session log — 2026-07-17/18: outage fix, VM disk, backup overhaul

## 1. Diagnosed and fixed the 5-day thermostat outage (v1.0.2)

- `climate.living_room` had been unavailable since 2026-07-12 ~04:40. HA restarted that morning (unclean shutdown); during startup a raw `asyncio.TimeoutError` from aiohttp escaped `async_setup_entry` (it is not an `aiohttp.ClientError` subclass, so no `except` clause caught it) and HA marked the config entry `setup_error` — a permanent state with no retry.
- Immediate recovery: config entry reload via the HA REST API.
- **v1.0.2** (commit `3b08921`):
  - `_convert_errors` and `_request_json_with_retry` now catch `asyncio.TimeoutError` / raw `aiohttp.ClientError` and retry them like connection errors.
  - `async_setup_entry` catches raw network errors → `ConfigEntryNotReady` (HA retries setup with backoff).
  - Consolidated the duplicate exception hierarchies: classes now live only in `aiosomecomfort/exceptions.py` and are re-exported by the package `__init__`. Previously `device.py` raised different class objects than the rest of the code caught (latent bug from the March review).
- Deployed via HACS (no SSH into the HAOS VM): GitHub release → `hacs/repository/refresh` (WebSocket) → `update.install` → HA restart. Verified with `manifest/get` and entry state `loaded`.

## 2. Grew the HA VM disk 64G → 128G

- Backups had been failing for a week: "not enough free space (1.1–1.3GB) left"; likely related to the July 12 unclean shutdown.
- On UnRaid: clean `virsh shutdown` → `qemu-img resize haos.qcow2 128G` → start. HAOS's `haos-expand` service auto-grew the data partition on boot (behavior confirmed in HAOS source before relying on it).
- Verified afterward via Supervisor host info: 125.3 GB total.
- On the post-resize boot, Honeywell login returned a null cookie and the entry landed in `setup_error` (reauth-wait, no retry) — recovered with an entry reload; became the motivation for item 4.

## 3. Backup overhaul

- Found **two** backup systems running: a legacy `automation.automatic_backup` (3 AM daily since 2025-12-20, unmanaged, never pruned → 196 backups / 52.3 GB) plus the modern managed system (daily, keep 3, local + Nabu Casa cloud).
- New setup:
  - UnRaid share `hass-backups` (array-only, private SMB) with a dedicated `hassbackup` user, persisted across reboots.
  - Supervisor CIFS mount `unraid_backups` in HA → backup agent `hassio.unraid_backups`.
  - Automatic backups → local (keep 3) + cloud + UnRaid (keep 30). Legacy automation disabled.
  - Two named manual backups archived to `hass-backups/manual-archive/` (sizes verified) before pruning.
  - Pruned 192 legacy backups (51.6 GB). VM now ~7.5 GB used / 112.6 GB free.
- Encryption per Jim's preference: local + UnRaid copies **unencrypted** (`protected: false` per agent); the Nabu Casa copy remains encrypted because their service rejects unencrypted uploads ("Cloud backups must be protected"). The encryption password is only needed for cloud restores (stored outside this repo).
- End-to-end verified: test backup reached all three agents with zero failures; UnRaid tar confirmed readable.

## 4. Null-cookie login fix (v1.0.3)

- A null auth cookie from Honeywell (site down / throttling) raised `AuthError` → `ConfigEntryAuthFailed` → reauth-wait with **no** auto-retry.
- **v1.0.3** (commit `641e6a5`): new `NullCookieError(ConnectionError)` — retryable; setup maps it to `ConfigEntryNotReady`; the coordinator's re-auth path applies the stale-data grace window to connection errors; real credential rejections still raise `AuthError` → reauth flow. The `MAX_LOGIN_ATTEMPTS`/10-minute lockout guard is unchanged.
- Exception routing proven by test; released, deployed via HACS, HA restarted, entry `loaded`, thermostat healthy.

## Open items

- **Omada DHCP reservation for the HA VM** (assignee: Jim) — VM is on DHCP; all API access depends on its current address.
- Unrelated issues noticed in logs: `opensprinkler` fails setup (`pyopensprinkler==0.7.3` dependency conflict); `emporia_vue` logs periodic API timeouts.

## Operational notes (no secrets here — see local agent memory / Bitwarden)

- Supervisor REST proxy (`/api/hassio/*`) returns 401 with the current token; the WebSocket `supervisor/api` command works. WS command ids must be unique per connection.
- HAOS host SSH is not enabled; the Samba and Advanced SSH add-ons exist as file-access paths into the VM.
- Deploy path for this integration: GitHub release → HACS refresh → `update.install` → HA restart.
