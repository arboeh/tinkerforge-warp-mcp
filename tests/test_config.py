import pytest

from tinkerforge_warp_mcp.config import ConfigError, Settings, load_settings


def test_defaults_without_env_or_flags() -> None:
    settings = load_settings([], {})

    assert settings == Settings()
    assert settings.mqtt_host == "localhost"
    assert settings.mqtt_port == 1883
    assert settings.base_topic == "warp"
    assert settings.read_only is False
    assert settings.max_current_a == 16.0


def test_environment_values_are_read() -> None:
    env = {
        "WARP_MQTT_HOST": "broker.lan",
        "WARP_MQTT_PORT": "8883",
        "WARP_MQTT_USER": "warp",
        "WARP_MQTT_PASSWORD": "s3cret",
        "WARP_BASE_TOPIC": "warp2/ABC",
        "WARP_READ_ONLY": "true",
        "WARP_MAX_CURRENT_A": "10",
        "WARP_LOG_LEVEL": "debug",
    }

    settings = load_settings([], env)

    assert settings.mqtt_host == "broker.lan"
    assert settings.mqtt_port == 8883
    assert settings.mqtt_user == "warp"
    assert settings.mqtt_password == "s3cret"
    assert settings.base_topic == "warp2/ABC"
    assert settings.read_only is True
    assert settings.max_current_a == 10.0
    assert settings.log_level == "DEBUG"


def test_cli_flags_win_over_environment() -> None:
    env = {"WARP_MQTT_HOST": "from-env", "WARP_BASE_TOPIC": "env/topic", "WARP_READ_ONLY": "true"}

    settings = load_settings(
        ["--mqtt-host", "from-cli", "--base-topic", "cli/topic", "--read-only", "false"], env
    )

    assert settings.mqtt_host == "from-cli"
    assert settings.base_topic == "cli/topic"
    assert settings.read_only is False


def test_read_only_flag_without_value_means_true() -> None:
    assert load_settings(["--read-only"], {}).read_only is True


@pytest.mark.parametrize("raw", ["true", "TRUE", "1", "yes", "on"])
def test_read_only_truthy_values(raw: str) -> None:
    assert load_settings([], {"WARP_READ_ONLY": raw}).read_only is True


@pytest.mark.parametrize("raw", ["false", "0", "no", "off"])
def test_read_only_falsy_values(raw: str) -> None:
    assert load_settings([], {"WARP_READ_ONLY": raw}).read_only is False


def test_read_only_garbage_is_rejected() -> None:
    with pytest.raises(ConfigError, match="WARP_READ_ONLY"):
        load_settings([], {"WARP_READ_ONLY": "maybe"})


def test_empty_env_value_counts_as_unset() -> None:
    settings = load_settings([], {"WARP_MQTT_HOST": "", "WARP_MQTT_USER": ""})

    assert settings.mqtt_host == "localhost"
    assert settings.mqtt_user is None


@pytest.mark.parametrize("raw", ["0", "65536", "abc", "-1"])
def test_invalid_port_is_rejected(raw: str) -> None:
    with pytest.raises(ConfigError, match="WARP_MQTT_PORT"):
        load_settings([], {"WARP_MQTT_PORT": raw})


@pytest.mark.parametrize("raw", ["5.9", "32.1", "nan", "inf", "abc"])
def test_invalid_max_current_is_rejected(raw: str) -> None:
    with pytest.raises(ConfigError, match="WARP_MAX_CURRENT_A"):
        load_settings([], {"WARP_MAX_CURRENT_A": raw})


@pytest.mark.parametrize("raw", ["warp/#", "warp/+/x", "/", "  "])
def test_invalid_base_topic_is_rejected(raw: str) -> None:
    with pytest.raises(ConfigError, match="WARP_BASE_TOPIC"):
        load_settings([], {"WARP_BASE_TOPIC": raw})


def test_base_topic_slashes_are_trimmed() -> None:
    assert load_settings([], {"WARP_BASE_TOPIC": "/warp2/ABC/"}).base_topic == "warp2/ABC"


def test_invalid_log_level_is_rejected() -> None:
    with pytest.raises(ConfigError, match="WARP_LOG_LEVEL"):
        load_settings([], {"WARP_LOG_LEVEL": "loud"})


def test_password_is_not_part_of_repr() -> None:
    settings = load_settings([], {"WARP_MQTT_PASSWORD": "s3cret"})

    assert "s3cret" not in repr(settings)


# --- transport ---------------------------------------------------------------
def test_default_transport_is_mqtt() -> None:
    assert load_settings([], {}).transport == "mqtt"


def test_http_transport_from_environment() -> None:
    settings = load_settings(
        [],
        {
            "WARP_TRANSPORT": "http",
            "WARP_HTTP_HOST": "warp3.local",
            "WARP_HTTP_USER": "admin",
            "WARP_HTTP_PASSWORD": "secret",
        },
    )

    assert (settings.transport, settings.http_host) == ("http", "warp3.local")
    assert settings.http_password == "secret"
    assert "secret" not in repr(settings)


def test_cli_overrides_http_host() -> None:
    settings = load_settings(
        ["--transport", "http", "--http-host", "a:8080"], {"WARP_HTTP_HOST": "b"}
    )

    assert settings.http_host == "a:8080"


@pytest.mark.parametrize(
    "env",
    [
        {"WARP_TRANSPORT": "ftp"},
        {"WARP_TRANSPORT": "http"},
        {"WARP_TRANSPORT": "http", "WARP_HTTP_HOST": "http://warp"},
        {"WARP_TRANSPORT": "http", "WARP_HTTP_HOST": "warp/evse"},
        {"WARP_TRANSPORT": "http", "WARP_HTTP_HOST": "user@warp"},
        {"WARP_TRANSPORT": "http", "WARP_HTTP_HOST": "warp", "WARP_HTTP_USER": "a"},
        {"WARP_TRANSPORT": "http", "WARP_HTTP_HOST": "warp", "WARP_HTTP_PASSWORD": "a"},
    ],
)
def test_invalid_transport_config_is_refused(env: dict[str, str]) -> None:
    with pytest.raises(ConfigError):
        load_settings([], env)


@pytest.mark.parametrize("host", ["[::::]", "999.999.999.999", "warp:0", "warp:99999"])
def test_invalid_http_host_is_a_config_error(host: str) -> None:
    with pytest.raises(ConfigError, match="WARP_HTTP_HOST"):
        load_settings([], {"WARP_TRANSPORT": "http", "WARP_HTTP_HOST": host})


@pytest.mark.parametrize("user", ["ad\nmin", "admin\x00", "a\x1b[31m"])
def test_http_user_with_control_characters_is_rejected(user: str) -> None:
    env = {
        "WARP_TRANSPORT": "http",
        "WARP_HTTP_HOST": "warp",
        "WARP_HTTP_USER": user,
        "WARP_HTTP_PASSWORD": "x",
    }

    with pytest.raises(ConfigError, match="WARP_HTTP_USER"):
        load_settings([], env)


def test_non_ascii_http_user_is_refused() -> None:
    env = {
        "WARP_TRANSPORT": "http",
        "WARP_HTTP_HOST": "warp",
        "WARP_HTTP_USER": "jürgen",
        "WARP_HTTP_PASSWORD": "x",
    }

    with pytest.raises(ConfigError, match="WARP_HTTP_USER"):
        load_settings([], env)
