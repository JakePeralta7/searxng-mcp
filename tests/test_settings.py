import dataclasses
from types import SimpleNamespace

import pytest

from searxng_mcp import __version__, runtime, server
from searxng_mcp.server import Settings, env_bool, load_settings
from tests.fakes import make_settings


def base_env(**overrides):
    env = {
        "SEARXNG_URL": "https://search.example",
    }
    env.update(overrides)
    return {k: v for k, v in env.items() if v is not None}


class TestLoadSettings:
    def test_defaults(self):
        s = load_settings(base_env())
        assert s == Settings(
            url="https://search.example",
            user_agent=f"searxng-mcp/{__version__}",
            timeout=30.0,
            tls_insecure=False,
            api_token="",
            language=None,
            safesearch=None,
            max_results=20,
            log_level="INFO",
        )

    def test_full_custom(self):
        s = load_settings(
            base_env(
                SEARXNG_API_TOKEN="secret",
                SEARXNG_USER_AGENT="my-agent/9.9",
                SEARXNG_TIMEOUT="60",
                SEARXNG_TLS_INSECURE="true",
                SEARXNG_LANGUAGE="en-US",
                SEARXNG_SAFESEARCH="2",
                SEARXNG_MAX_RESULTS="50",
                SEARXNG_LOG_LEVEL="debug",
            )
        )
        assert s.api_token == "secret"
        assert s.user_agent == "my-agent/9.9"
        assert s.timeout == 60.0
        assert s.tls_insecure is True
        assert s.language == "en-US"
        assert s.safesearch == 2
        assert s.max_results == 50
        assert s.log_level == "DEBUG"

    def test_url_trailing_slash_stripped(self):
        s = load_settings(base_env(SEARXNG_URL="https://search.example/"))
        assert s.url == "https://search.example"

    def test_url_subpath_is_preserved(self):
        s = load_settings(base_env(SEARXNG_URL="https://search.example/searxng/"))
        assert s.url == "https://search.example/searxng"

    def test_blank_optional_user_agent_defaults(self):
        s = load_settings(base_env(SEARXNG_USER_AGENT="   "))
        assert s.user_agent == f"searxng-mcp/{__version__}"

    def test_blank_optional_language_and_safesearch_are_none(self):
        s = load_settings(base_env(SEARXNG_LANGUAGE="  ", SEARXNG_SAFESEARCH="  "))
        assert s.language is None
        assert s.safesearch is None

    def test_missing_url_raises(self):
        with pytest.raises(RuntimeError, match="SEARXNG_URL"):
            load_settings({})

    def test_blank_url_raises(self):
        with pytest.raises(RuntimeError, match="SEARXNG_URL"):
            load_settings(base_env(SEARXNG_URL="  "))

    @pytest.mark.parametrize("value", ["search.example", "ftp://search.example", "https://"])
    def test_invalid_url_raises(self, value):
        with pytest.raises(RuntimeError, match="absolute http"):
            load_settings(base_env(SEARXNG_URL=value))

    @pytest.mark.parametrize(
        "value",
        [
            "https://user:pass@search.example",
            "https://user@search.example",
        ],
    )
    def test_url_credentials_are_rejected(self, value):
        with pytest.raises(RuntimeError, match="must not contain credentials"):
            load_settings(base_env(SEARXNG_URL=value))

    @pytest.mark.parametrize(
        "value",
        [
            "https://search.example?token=secret",
            "https://search.example/searxng?x=1",
            "https://search.example/searxng#fragment",
        ],
    )
    def test_url_query_and_fragment_are_rejected(self, value):
        with pytest.raises(RuntimeError, match="must not contain a query string or fragment"):
            load_settings(base_env(SEARXNG_URL=value))

    @pytest.mark.parametrize("value", ["true", "TRUE", "1", "Yes", "on"])
    def test_bool_true_variants(self, value):
        assert load_settings(base_env(SEARXNG_TLS_INSECURE=value)).tls_insecure is True

    @pytest.mark.parametrize("value", ["false", "FALSE", "0", "No", "off"])
    def test_bool_false_variants(self, value):
        assert load_settings(base_env(SEARXNG_TLS_INSECURE=value)).tls_insecure is False

    def test_invalid_bool_raises(self):
        with pytest.raises(RuntimeError, match="SEARXNG_TLS_INSECURE"):
            load_settings(base_env(SEARXNG_TLS_INSECURE="maybe"))

    def test_invalid_timeout_raises(self):
        with pytest.raises(RuntimeError, match="SEARXNG_TIMEOUT"):
            load_settings(base_env(SEARXNG_TIMEOUT="abc"))

    def test_nonpositive_timeout_raises(self):
        with pytest.raises(RuntimeError, match="SEARXNG_TIMEOUT"):
            load_settings(base_env(SEARXNG_TIMEOUT="0"))

    @pytest.mark.parametrize("value", ["nan", "NaN", "inf", "-inf", "1e309"])
    def test_nonfinite_timeout_raises(self, value):
        with pytest.raises(RuntimeError, match="finite positive"):
            load_settings(base_env(SEARXNG_TIMEOUT=value))

    @pytest.mark.parametrize("value", ["DEBUG", "info", "Warning", "ERROR", "critical"])
    def test_log_level_is_normalized(self, value):
        assert load_settings(base_env(SEARXNG_LOG_LEVEL=value)).log_level == value.upper()

    def test_invalid_log_level_raises(self):
        with pytest.raises(RuntimeError, match="SEARXNG_LOG_LEVEL"):
            load_settings(base_env(SEARXNG_LOG_LEVEL="verbose"))

    @pytest.mark.parametrize("value", ["3", "-1", "abc"])
    def test_invalid_safesearch_raises(self, value):
        with pytest.raises(RuntimeError, match="SEARXNG_SAFESEARCH"):
            load_settings(base_env(SEARXNG_SAFESEARCH=value))

    def test_safesearch_zero_is_valid(self):
        assert load_settings(base_env(SEARXNG_SAFESEARCH="0")).safesearch == 0

    def test_max_results(self):
        assert load_settings(base_env()).max_results == 20
        assert load_settings(base_env(SEARXNG_MAX_RESULTS="100")).max_results == 100
        assert load_settings(base_env(SEARXNG_MAX_RESULTS="  7 ")).max_results == 7

    @pytest.mark.parametrize("value", ["0", "-1", "101", "abc"])
    def test_invalid_max_results_raises(self, value):
        with pytest.raises(RuntimeError, match="SEARXNG_MAX_RESULTS"):
            load_settings(base_env(SEARXNG_MAX_RESULTS=value))

    def test_api_token_is_not_in_repr(self):
        settings = load_settings(base_env(SEARXNG_API_TOKEN="super-secret"))
        assert "super-secret" not in repr(settings)


class TestEnvBool:
    def test_unset_returns_default(self):
        assert env_bool("NOPE", {}, True) is True
        assert env_bool("NOPE", {}, False) is False

    def test_blank_returns_default(self):
        assert env_bool("NOPE", {"NOPE": ""}, True) is True


def test_settings_frozen():
    s = load_settings(base_env())
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.url = "other"  # type: ignore[misc]


def test_main_wires_settings_and_runs_stdio(monkeypatch):
    settings = make_settings(
        max_results=7,
        language="de",
        safesearch=1,
        log_level="DEBUG",
    )
    calls = {}
    fake_mcp = SimpleNamespace(run=lambda **kwargs: calls.setdefault("run", kwargs))

    monkeypatch.setattr(server, "load_settings", lambda: settings)
    monkeypatch.setattr(server, "create_client", lambda _settings: object())
    monkeypatch.setattr(
        server, "_configure_logging", lambda level: calls.setdefault("level", level)
    )
    monkeypatch.setattr(runtime, "mcp", fake_mcp)

    server.main()

    assert calls["level"] == "DEBUG"
    assert calls["run"] == {"transport": "stdio"}
    assert runtime.get_max_results() == 7
    assert runtime.get_default_language() == "de"
    assert runtime.get_default_safesearch() == 1
