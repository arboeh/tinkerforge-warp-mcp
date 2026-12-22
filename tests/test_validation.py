import pytest

from tinkerforge_warp_mcp.validation import (
    ValidationError,
    effective_max_current_a,
    validate_action,
    validate_current_a,
    validate_phases,
)


@pytest.mark.parametrize(
    ("amps", "milliamps"),
    [(0, 0), (0.0, 0), (-0.0, 0), (6, 6000), (6.0, 6000), (10.5, 10500), (16, 16000)],
)
def test_current_is_converted_to_milliamps(amps: float, milliamps: int) -> None:
    assert validate_current_a(amps, 16.0) == milliamps


@pytest.mark.parametrize("amps", [-1, 0.5, 5.9, 5.999, 16.1, 32, 100])
def test_current_outside_range_is_rejected(amps: float) -> None:
    with pytest.raises(ValidationError, match="außerhalb"):
        validate_current_a(amps, 16.0)


@pytest.mark.parametrize("value", [True, False, "10", None, [10], {"a": 1}, b"10"])
def test_current_with_wrong_type_is_rejected(value: object) -> None:
    with pytest.raises(ValidationError, match="Zahl"):
        validate_current_a(value, 16.0)


@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_current_non_finite_is_rejected(value: float) -> None:
    with pytest.raises(ValidationError, match="endlich"):
        validate_current_a(value, 16.0)


def test_current_up_to_configured_maximum_is_allowed() -> None:
    assert validate_current_a(20, 20.0) == 20000
    with pytest.raises(ValidationError):
        validate_current_a(20.1, 20.0)


def test_current_never_exceeds_absolute_ceiling() -> None:
    assert effective_max_current_a(99.0) == 32.0
    assert validate_current_a(32, 99.0) == 32000
    with pytest.raises(ValidationError):
        validate_current_a(33, 99.0)


def test_error_message_names_allowed_range() -> None:
    with pytest.raises(ValidationError) as excinfo:
        validate_current_a(40, 16.0)

    message = str(excinfo.value)
    assert "0" in message
    assert "6" in message
    assert "16" in message


@pytest.mark.parametrize("phases", [1, 3])
def test_valid_phases_pass(phases: int) -> None:
    assert validate_phases(phases) == phases


@pytest.mark.parametrize("phases", [0, 2, 4, -1, True, False, "3", 3.0, None])
def test_invalid_phases_are_rejected(phases: object) -> None:
    with pytest.raises(ValidationError, match="1 oder 3"):
        validate_phases(phases)


@pytest.mark.parametrize("action", ["start", "stop"])
def test_valid_actions_pass(action: str) -> None:
    assert validate_action(action) == action


@pytest.mark.parametrize("action", ["START", "pause", "", None, 1, True])
def test_invalid_actions_are_rejected(action: object) -> None:
    with pytest.raises(ValidationError, match="start"):
        validate_action(action)
