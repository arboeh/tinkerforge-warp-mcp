# MQTT topics

All topics are relative to the base topic (`WARP_BASE_TOPIC`, default `warp`). A WARP charger
publishes below its configured MQTT prefix, for example `warp2/<uid>`; set the whole prefix as
base topic. The server subscribes to `<base>/#`.

Messages above 64 KiB are discarded and not cached. Messages on the command topics below are not
cached either.

**Status column**

- **verified**: confirmed on a real WARP3 by the author (earlier Home Assistant setup);
  `evse/*` and `power_manager/*` topics are also used by [warp3-charger](https://github.com/holzwerkstatt/warp3-charger)
- **unverified**: taken from the WARP API documentation, never exercised on hardware by this project

## State topics (read)

| Suffix | Fields used | Status |
| --- | --- | --- |
| `evse/state` | `iec61851_state`, `charger_state`, `allowed_charging_current` (mA), `error_state` | verified |
| `evse/external_current` | `current` (mA), not evaluated yet | verified |
| `meters/1/value_ids` | JSON list of meter value IDs | verified |
| `meters/1/values` | JSON list, same order and length as `value_ids` | verified |
| `power_manager/state` | `is_3phase` (bool), `external_control`, `config_error_flags` | `is_3phase` unverified, rest verified |
| `charge_limits/state` | `start_timestamp_ms`, `target_timestamp_ms`, `start_energy_kwh`, `target_energy_kwh` | verified |

## Command topics (write)

| Suffix | Payload | Tool | Status |
| --- | --- | --- | --- |
| `evse/set_external_current` | `{"current": <mA>}` | `set_charging_current` | verified |
| `evse/start_charging` | `null` | `control_charging` (`start`) | verified |
| `evse/stop_charging` | `null` | `control_charging` (`stop`) | verified |
| `power_manager/external_control_update` | `{"phases_wanted": 1 \| 3}` | `set_phase_switching` | **unverified** |

The phase topic and payload come from the WARP API documentation and were never written on hardware; test it against your charger before relying on it. The tool answer and
description carry the same warning.

## Units

| Value | Raw unit | Reported as |
| --- | --- | --- |
| allowed charging current | mA | A (`/ 1000`) |
| external current command | mA | tool argument in A, sent as mA (`round(A * 1000)`) |
| total power (value ID 74) | W | W and kW (`/ 1000`) |
| total energy (value ID 213) | kWh | kWh |
| voltage / current / power per phase | V / A / W | unchanged |

## IEC 61851 states (`evse/state.iec61851_state`)

| Raw | Meaning |
| --- | --- |
| 0 | A: no vehicle connected |
| 1 | B: vehicle connected, not charging |
| 2 | C: vehicle charging |
| 3 | D: vehicle charging with ventilation |
| 4 | error |

Other raw values are passed through as `unbekannt (Rohwert n)`. The meaning of `charger_state` and
`error_state` is not documented in the reference implementation, so both are reported as raw numbers.

## Meter value IDs

`meters/1/values[i]` belongs to `meters/1/value_ids[i]`. Values are assigned **by ID**, never by
fixed position. IDs seen with a Shelly 3EM Pro; other meters may use other IDs, a
missing ID is reported as `null`.

| ID | Quantity |
| --- | --- |
| 1 / 2 / 3 | voltage L1 / L2 / L3 (V) |
| 13 / 17 / 21 | current L1 / L2 / L3 (A) |
| 39 / 48 / 57 | power L1 / L2 / L3 (W) |
| 74 | total power (W) |
| 213 | total energy (kWh) |

If `value_ids` and `values` differ in length, or one of them has not arrived yet, the tools answer
"Zählerdaten unvollständig" instead of guessing.

## Differences to the original task text

The task text mentioned `warp2/<uid>/...` and `meter/values`. This project uses a free base topic
and `meters/1/values`, as seen on a real WARP3.
