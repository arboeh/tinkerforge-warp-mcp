import json
from datetime import UTC, datetime, timedelta

import pytest

from tinkerforge_warp_mcp.models import iec_label
from tinkerforge_warp_mcp.parsing import (
    ParseError,
    parse_charge_history,
    parse_charge_limits,
    parse_charging_slots,
    parse_current_charge,
    parse_evse_state,
    parse_meter,
    parse_power_history,
    parse_power_manager_state,
)

from .conftest import CURRENT_CHARGE, VALUE_IDS, VALUES, payload, slots_payload


def test_evse_state_converts_milliamps_to_amps() -> None:
    state = parse_evse_state(
        payload(
            {
                "iec61851_state": 2,
                "charger_state": 3,
                "allowed_charging_current": 13500,
                "error_state": 0,
            }
        )
    )

    assert state.allowed_current_a == 13.5
    assert state.iec61851_state == 2
    assert state.charger_state == 3
    assert state.error_state == 0


def test_evse_state_missing_fields_become_none() -> None:
    state = parse_evse_state(payload({}))

    assert state.iec61851_state is None
    assert state.allowed_current_a is None


@pytest.mark.parametrize(
    ("raw", "text"),
    [(0, "A"), (1, "B"), (2, "C"), (3, "D"), (4, "Fehler")],
)
def test_iec_states_have_plain_text(raw: int, text: str) -> None:
    assert text in iec_label(raw)


def test_unknown_iec_state_keeps_raw_value() -> None:
    assert "42" in iec_label(42)
    assert iec_label(None) == "unbekannt"


def test_evse_state_as_dict_contains_label_and_raw() -> None:
    data = parse_evse_state(payload({"iec61851_state": 2})).as_dict()

    assert data["iec61851_state"] == 2
    assert "C" in str(data["iec61851_label"])


@pytest.mark.parametrize("raw", [b"not json", b"\xff\xfe", b"[1, 2]", b'"text"'])
def test_evse_state_rejects_unusable_payloads(raw: bytes) -> None:
    with pytest.raises(ParseError):
        parse_evse_state(raw)


def test_meter_maps_values_by_id() -> None:
    meter = parse_meter(payload(VALUE_IDS), payload(VALUES))

    assert meter.voltage_v == (230.1, 231.2, 229.8)
    assert meter.current_a == (10.0, 11.0, 12.0)
    assert meter.power_w == (2300.0, 2530.0, 2750.0)
    assert meter.power_total_w == 7580.0
    assert meter.energy_total_kwh == 1234.5


def test_meter_assignment_survives_changed_id_order() -> None:
    ids = list(reversed(VALUE_IDS))
    values = list(reversed(VALUES))

    meter = parse_meter(payload(ids), payload(values))

    assert meter.power_total_w == 7580.0
    assert meter.voltage_v[0] == 230.1


def test_meter_missing_ids_become_none() -> None:
    meter = parse_meter(payload([74]), payload([500.0]))

    assert meter.power_total_w == 500.0
    assert meter.voltage_v == (None, None, None)
    assert meter.energy_total_kwh is None


def test_meter_converts_watts_to_kilowatts() -> None:
    meter = parse_meter(payload([74]), payload([7580.0]))

    assert meter.power_total_kw == 7.58
    assert meter.as_dict()["power_total_kw"] == 7.58


def test_meter_null_and_nan_values_become_none() -> None:
    raw_values = b"[null, NaN, 230.0]"

    meter = parse_meter(payload([1, 2, 3]), raw_values)

    assert meter.voltage_v == (None, None, 230.0)


def test_meter_length_mismatch_reports_incomplete_data() -> None:
    with pytest.raises(ParseError, match="Zählerdaten unvollständig"):
        parse_meter(payload([1, 2, 3]), payload([230.0]))


def test_meter_non_list_reports_incomplete_data() -> None:
    with pytest.raises(ParseError, match="Zählerdaten unvollständig"):
        parse_meter(payload({"a": 1}), payload([1]))


def test_meter_invalid_id_is_rejected() -> None:
    with pytest.raises(ParseError, match="value_id"):
        parse_meter(payload(["x"]), payload([1.0]))


def test_power_manager_state() -> None:
    state = parse_power_manager_state(
        payload({"is_3phase": False, "external_control": 1, "config_error_flags": 0})
    )

    assert state.is_3phase is False
    assert state.as_dict()["phases_active"] == 1


def test_power_manager_non_bool_phase_flag_is_ignored() -> None:
    state = parse_power_manager_state(payload({"is_3phase": "yes"}))

    assert state.is_3phase is None
    assert state.as_dict()["phases_active"] is None


def test_charge_limits_handle_null_values() -> None:
    limits = parse_charge_limits(
        payload({"start_timestamp_ms": 1000, "target_timestamp_ms": None, "start_energy_kwh": 2})
    )

    assert limits.start_timestamp_ms == 1000
    assert limits.target_timestamp_ms is None
    assert limits.start_energy_kwh == 2.0
    assert limits.target_energy_kwh is None


def test_bool_is_not_a_number() -> None:
    state = parse_evse_state(json.dumps({"allowed_charging_current": True}).encode())

    assert state.allowed_current_a is None


def test_huge_integer_value_becomes_none() -> None:
    raw = b'{"allowed_charging_current": ' + b"9" * 400 + b"}"

    assert parse_evse_state(raw).allowed_current_a is None


def test_deeply_nested_json_raises_parse_error() -> None:
    with pytest.raises(ParseError):
        parse_evse_state(b"[" * 100000 + b"]" * 100000)


def test_integer_over_python_digit_limit_raises_parse_error() -> None:
    with pytest.raises(ParseError):
        parse_evse_state(b'{"allowed_charging_current": ' + b"9" * 5000 + b"}")


# --- charge history ----------------------------------------------------------
def _charge(minutes: int, kwh: float | None, seconds: int = 600, user: int = 0) -> dict:
    return {
        "timestamp_minutes": minutes,
        "charge_duration": seconds,
        "user_id": user,
        "energy_charged": kwh,
    }


def test_history_is_newest_first_and_limited() -> None:
    raw = json.dumps([_charge(1000, 1.0), _charge(2000, 2.0), _charge(3000, 3.0)]).encode()

    history = parse_charge_history(raw, 2)

    assert [session.energy_kwh for session in history] == [3.0, 2.0]


def test_history_start_is_iso_time_or_none_without_clock() -> None:
    raw = json.dumps([_charge(0, 1.0), _charge(28_000_000, 2.0)]).encode()

    newest, oldest = parse_charge_history(raw, 10)

    assert newest.start is not None
    assert newest.start.startswith("2023-03-")
    assert oldest.start is None


def test_history_keeps_broken_entries_as_none() -> None:
    raw = json.dumps([_charge(1000, None), "junk"]).encode()

    history = parse_charge_history(raw, 10)

    assert len(history) == 1
    assert history[0].energy_kwh is None


def test_history_rejects_non_list() -> None:
    with pytest.raises(ParseError):
        parse_charge_history(b"{}", 10)


# --- facts read from a real WARP3 (firmware 2.15.0) --------------------------
def test_energy_falls_back_to_import_counter_209() -> None:
    meter = parse_meter(payload([74, 209, 211]), payload([0.0, 994.29, 0.19]))

    assert meter.energy_total_kwh == 994.29


def test_energy_id_213_keeps_priority() -> None:
    meter = parse_meter(payload([209, 213]), payload([1.0, 2.0]))

    assert meter.energy_total_kwh == 2.0


def test_phases_come_from_low_level_state() -> None:
    state = parse_power_manager_state(
        payload({"config_error_flags": 0, "external_control": 0}),
        payload({"is_3phase": True}),
    )

    assert state.is_3phase is True


def test_broken_low_level_state_only_loses_the_phases() -> None:
    state = parse_power_manager_state(payload({"external_control": 0}), b"junk")

    assert (state.is_3phase, state.external_control) == (None, 0)


def test_energy_total_falls_back_when_primary_value_is_null() -> None:
    meter = parse_meter(b"[213, 209]", b"[null, 994.5]")

    assert meter.energy_total_kwh == 994.5


def test_invalid_value_id_is_not_echoed_in_full() -> None:
    with pytest.raises(ParseError) as caught:
        parse_meter(payload(["A\n" + "x" * 5000]), payload([1.0]))

    assert len(str(caught.value)) < 150
    assert str(caught.value).isprintable()


# --- 1.1 read values ---------------------------------------------------------
def test_slots_report_lowest_active_limit_and_its_source() -> None:
    slots = parse_charging_slots(slots_payload(s0=(16000, True), s8=(0, True), s9=(6000, False)))

    assert len(slots) == 18
    assert (slots[8].name, slots[8].max_current_a, slots[8].active) == ("external", 0.0, True)
    assert slots[0].name == "incoming_cable"


def test_slots_name_unknown_index() -> None:
    raw = payload([{"max_current": 6000, "active": True}] * 19)

    assert parse_charging_slots(raw)[18].name == "slot_18"


@pytest.mark.parametrize("raw", [b"{}", b"nonsense", b"[1]"])
def test_slots_reject_wrong_format(raw: bytes) -> None:
    with pytest.raises(ParseError):
        parse_charging_slots(raw)


def test_current_charge_of_connected_vehicle() -> None:
    charge = parse_current_charge(payload(CURRENT_CHARGE))

    assert charge is not None
    assert charge.user_id == 0
    assert charge.start is not None
    assert charge.start_minutes == 29969985
    assert charge.meter_start_kwh is None
    assert "authorization_info" not in charge.as_dict()


def test_current_charge_idle_is_none() -> None:
    assert parse_current_charge(payload({**CURRENT_CHARGE, "user_id": -1})) is None


def test_current_charge_without_user_id_is_an_error() -> None:
    with pytest.raises(ParseError):
        parse_current_charge(payload({}))


NOW = datetime(2026, 12, 25, 12, 0, tzinfo=UTC)


def test_history_is_condensed_per_hour_from_newest() -> None:
    samples = [100] * 15 + [None] * 14 + [3000]
    hours = parse_power_history(payload({"offset": 60_000, "samples": samples}), 48, NOW)

    assert [(h.avg_w, h.max_w, h.samples) for h in hours] == [(100, 100, 15), (3000, 3000, 1)]
    assert datetime.fromisoformat(hours[-1].end) == NOW - timedelta(minutes=1)
    assert datetime.fromisoformat(hours[0].end) == NOW - timedelta(minutes=61)


def test_history_limits_hours_and_marks_gaps() -> None:
    hours = parse_power_history(payload({"offset": 0, "samples": [5] * 30 + [None] * 15}), 2, NOW)

    assert [(h.avg_w, h.samples) for h in hours] == [(5, 15), (None, 0)]


@pytest.mark.parametrize(
    "raw", [b"[]", b'{"offset": 0}', b'{"samples": []}', b'{"offset": 1e30, "samples": [1]}']
)
def test_history_rejects_wrong_format(raw: bytes) -> None:
    with pytest.raises(ParseError):
        parse_power_history(raw, 48, NOW)


@pytest.mark.parametrize(
    "raw",
    [
        b"[]",
        payload([{"max_current": 6000, "active": True}] * 33),
        payload([{"max_current": 0, "active": 1}]),
        payload([{"max_current": 0}]),
    ],
)
def test_slots_reject_unusable_lists(raw: bytes) -> None:
    with pytest.raises(ParseError):
        parse_charging_slots(raw)


def test_history_treats_implausible_samples_as_gaps() -> None:
    raw = payload({"offset": 0, "samples": [1e308, 1e308, -1e308, 2000]})

    hours = parse_power_history(raw, 48, NOW)

    assert [(h.avg_w, h.max_w, h.samples) for h in hours] == [(2000, 2000, 1)]


@pytest.mark.parametrize("minutes", [1e307, 99999999999])
def test_current_charge_drops_unrepresentable_start(minutes: float) -> None:
    charge = parse_current_charge(payload({**CURRENT_CHARGE, "timestamp_minutes": minutes}))

    assert charge is not None
    assert (charge.start, charge.start_minutes) == (None, None)
