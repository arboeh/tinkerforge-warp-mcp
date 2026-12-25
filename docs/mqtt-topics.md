# MQTT topics

All topics are relative to the base topic (`WARP_BASE_TOPIC`, default `warp`). A WARP charger
publishes below its configured MQTT prefix, for example `warp2/<uid>`; set the whole prefix as
base topic. The server subscribes to `<base>/#`.

Only the state topics below are cached, up to 64 KiB per message; everything else is ignored.

**Status column**

- **verified**: confirmed on a real WARP3 by the author (earlier Home Assistant setup);
  `evse/*` and `power_manager/*` topics are also used by [warp3-charger](https://github.com/holzwerkstatt/warp3-charger)

Read paths were checked over HTTP, and all four command topics over MQTT and HTTP, on a WARP3
Charger Smart, firmware 2.15.0, without authentication.

## HTTP

With `WARP_TRANSPORT=http` the same suffixes are paths below `http://<WARP_HTTP_HOST>/`. State
paths are read with GET, commands are sent with POST. The server never sends GET to a command
path, because the firmware runs commands without payload on GET.

## State topics (read)

| Suffix | Fields used | Status |
| --- | --- | --- |
| `evse/state` | `iec61851_state`, `charger_state`, `allowed_charging_current` (mA), `error_state` | verified |
| `evse/external_current` | `current` (mA), not evaluated yet | verified |
| `meters/1/value_ids` | JSON list of meter value IDs | verified |
| `meters/1/values` | JSON list, same order and length as `value_ids` | verified |
| `power_manager/state` | `external_control`, `config_error_flags` | verified |
| `power_manager/low_level_state` | `is_3phase` (bool); debug object of the firmware, may change | verified |
| `charge_tracker/last_charges` | `timestamp_minutes` (0 = no clock), `charge_duration` (s), `user_id`, `energy_charged` (kWh, `null` without meter record); at most 30 entries | verified (HTTP) |
| `charge_limits/state` | `start_timestamp_ms`, `target_timestamp_ms`, `start_energy_kwh`, `target_energy_kwh` | verified |
| `evse/slots` | list of `max_current` (mA), `active`, `clear_on_disconnect`; the index names the source | verified (MQTT, HTTP) |
| `charge_tracker/current_charge` | `user_id` (-1 = no open charge), `timestamp_minutes`, `meter_start` (`null` without meter record) | verified (MQTT, HTTP; vehicle connected) |
| `meters/1/history` | `offset` (ms since newest sample), `samples` (W, one per 4 min, 48 h, `null` = gap); **HTTP only** | verified (HTTP) |

### Charging slots

Index order of `evse/slots`, taken from the firmware source (`evse_common.h`):
0 incoming_cable, 1 outgoing_cable, 2 shutdown_input, 3 gp_input, 4 autostart_button, 5 global,
6 user, 7 charge_manager, 8 external (written by `set_charging_current`), 9 modbus_tcp,
10 modbus_tcp_enable, 11 ocpp, 12 charge_limits, 13 require_meter, 14 automation, 15 eebus,
16 p14a_enwg, 17 ove_r37. The lowest `max_current` of all active slots applies; 0 blocks charging.

## Command topics (write)

| Suffix | Payload | Tool | Status |
| --- | --- | --- | --- |
| `evse/external_current_update` | `{"current": <mA>}` | `set_charging_current` | verified |
| `evse/start_charging` | `null` | `control_charging` (`start`) | verified |
| `evse/stop_charging` | `null` | `control_charging` (`stop`) | verified |
| `power_manager/external_control_update` | `{"phases_wanted": 1 \| 3}` | `set_phase_switching` | verified |

`set_phase_switching` needs a power manager that allows external control; check the result in
`power_manager.phases_active`.

## Units

| Value | Raw unit | Reported as |
| --- | --- | --- |
| allowed charging current | mA | A (`/ 1000`) |
| external current command | mA | tool argument in A, sent as mA (`round(A * 1000)`) |
| total power (value ID 74) | W | W and kW (`/ 1000`) |
| total energy (value ID 213, else 209) | kWh | kWh |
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
| 209 | imported energy (kWh), used when 213 is missing |
| 211 | exported energy (kWh), not evaluated |

If `value_ids` and `values` differ in length, or one of them has not arrived yet, the tools answer
"Zählerdaten unvollständig" instead of guessing.

## Differences to the original task text

The task text mentioned `warp2/<uid>/...` and `meter/values`. This project uses a free base topic
and `meters/1/values`, as seen on a real WARP3.
