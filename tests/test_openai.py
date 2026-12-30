import os
from unittest import mock

import pytest
import yaml

from app.utils import openai as oa

try:
    import httpx2 as httpx  # HTTP library of openai>=3
except ImportError:
    import httpx


ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

CONFIG = {
    "model": "gpt-3.5-turbo",
    "temperature": 0,
    "max_completion_tokens": 500,
    "safety": True,
    "openai_api_key": "config-key",
}


# ---------- set_api_key ----------

def test_set_api_key_uses_env_var(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "env-key")
    with mock.patch.object(oa.dotenv, "load_dotenv"):
        oa.set_api_key(CONFIG)
    assert oa.openai.api_key == "env-key"


def test_set_api_key_falls_back_to_config(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with mock.patch.object(oa.dotenv, "load_dotenv"):
        oa.set_api_key(CONFIG)
    assert oa.openai.api_key == "config-key"


def test_set_api_key_calls_load_dotenv(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "env-key")
    with mock.patch.object(oa.dotenv, "load_dotenv") as load:
        oa.set_api_key(CONFIG)
    load.assert_called_once()


@pytest.mark.parametrize("config", [None, {}, {"openai_api_key": None}, {"openai_api_key": ""}])
def test_set_api_key_missing_everywhere_exits(config, capsys):
    with mock.patch.object(oa.dotenv, "load_dotenv"):
        with pytest.raises(SystemExit) as exc:
            oa.set_api_key(config)
    assert exc.value.code == -1
    assert "No OpenAI API key found" in capsys.readouterr().out


def test_set_api_key_skips_placeholder_env_var(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "<YOUR_OPENAI_API_KEY(example: sk-xxx)>")
    with mock.patch.object(oa.dotenv, "load_dotenv"):
        oa.set_api_key(CONFIG)
    assert oa.openai.api_key == "config-key"


def test_placeholders_in_example_files_are_detected():
    with open(os.path.join(ROOT, "config.yaml.example")) as file:
        assert oa.is_placeholder_api_key(yaml.safe_load(file)["openai_api_key"])
    with open(os.path.join(ROOT, ".env.example")) as file:
        assert oa.is_placeholder_api_key(file.read().strip().split("=", 1)[1])


def test_real_looking_key_is_not_a_placeholder():
    assert not oa.is_placeholder_api_key("sk-proj-Ab1_cD2-eF3")


# ---------- get_os_friendly_name ----------

def test_os_name_linux():
    with mock.patch.object(oa.platform, "system", return_value="Linux"), \
         mock.patch.object(oa.distro, "name", return_value="Ubuntu 22.04 LTS") as name:
        assert oa.get_os_friendly_name() == "Linux/Ubuntu 22.04 LTS"
    name.assert_called_once_with(pretty=True)


def test_os_name_windows():
    with mock.patch.object(oa.platform, "system", return_value="Windows"):
        assert oa.get_os_friendly_name() == "Windows"


def test_os_name_darwin():
    with mock.patch.object(oa.platform, "system", return_value="Darwin"):
        assert oa.get_os_friendly_name() == "Darwin/macOS"


def test_os_name_other():
    with mock.patch.object(oa.platform, "system", return_value="FreeBSD"):
        assert oa.get_os_friendly_name() == "FreeBSD"


# ---------- get_system_prompt ----------

TEMPLATE = "You run {shell} on {os}. Question: "


def _patch_template(template=TEMPLATE):
    return mock.patch("builtins.open", mock.mock_open(read_data=template))


def test_system_prompt_is_read_next_to_module():
    with _patch_template() as opened, mock.patch.object(oa, "get_os_friendly_name", return_value="X"):
        oa.get_system_prompt("/bin/bash")
    assert opened.call_args[0][0] == os.path.join(ROOT, "app", "utils", "system_prompt.txt")


def test_system_prompt_substitutes_and_strips():
    with _patch_template(), mock.patch.object(oa, "get_os_friendly_name", return_value="Darwin/macOS"):
        assert oa.get_system_prompt("/bin/zsh") == "You run /bin/zsh on Darwin/macOS. Question:"


def test_system_prompt_replaces_every_placeholder():
    with _patch_template("{shell} and {shell} on {os} and {os}"), \
         mock.patch.object(oa, "get_os_friendly_name", return_value="OS"):
        assert oa.get_system_prompt("/bin/sh") == "/bin/sh and /bin/sh on OS and OS"


def test_system_prompt_from_real_template_file():
    with mock.patch.object(oa, "get_os_friendly_name", return_value="Linux/Test"):
        system = oa.get_system_prompt("/bin/bash")
    assert "{shell}" not in system and "{os}" not in system
    assert "/bin/bash command translation engine on Linux/Test" in system


# ---------- format_question ----------

@pytest.mark.parametrize("text, expected", [
    ("list files", "list files?"),
    ("what time is it?", "what time is it?"),
    ("show disk usage.", "show disk usage."),
    ("  list files \n", "list files?"),
])
def test_format_question(text, expected):
    assert oa.format_question(text) == expected


# ---------- get_max_completion_tokens ----------

@pytest.mark.parametrize("config, expected", [
    ({"max_completion_tokens": 10, "max_tokens": 20}, 10),
    ({"max_tokens": 20}, 20),  # key used by v0.1 config files
    ({}, None),
])
def test_get_max_completion_tokens(config, expected):
    assert oa.get_max_completion_tokens(config) == expected


# ---------- call_open_ai ----------

def _fake_response(content, finish_reason="stop"):
    resp = mock.MagicMock()
    resp.choices[0].message.content = content
    resp.choices[0].finish_reason = finish_reason
    return resp


@pytest.fixture
def create():
    """The mocked client.chat.completions.create; no request leaves the machine."""
    with mock.patch.object(oa.openai, "OpenAI") as client_class, \
         mock.patch.object(oa.openai, "api_key", "test-key"):
        create = client_class.return_value.chat.completions.create
        create.client_class = client_class
        create.return_value = _fake_response("ls")
        yield create


def _api_error(error_class, status, **body):
    request = httpx.Request("POST", "https://api.openai.com/v1/chat/completions")
    return error_class(body.get("message", "error"), response=httpx.Response(status, request=request), body=body)


def test_unmocked_api_call_is_blocked(monkeypatch):
    """The conftest guard stops a test that forgets to mock the client."""
    monkeypatch.setattr(oa.openai, "api_key", "test-key")
    with pytest.raises(AssertionError, match="must not call the OpenAI API"):
        oa.call_open_ai("list files", "/bin/bash", CONFIG)


@pytest.mark.parametrize("query", ["", "   "])
def test_call_open_ai_empty_query_exits(query, create, capsys):
    with pytest.raises(SystemExit) as exc:
        oa.call_open_ai(query, "/bin/bash", CONFIG)
    assert exc.value.code == -1
    assert "No user prompt specified." in capsys.readouterr().out
    create.assert_not_called()


def test_call_open_ai_returns_stripped_content(create):
    create.return_value = _fake_response("  ls -la \n")
    assert oa.call_open_ai("list files", "/bin/bash", CONFIG) == "ls -la"


def test_call_open_ai_returns_empty_string_without_content(create):
    create.return_value = _fake_response(None)
    assert oa.call_open_ai("list files", "/bin/bash", CONFIG) == ""


def test_call_open_ai_passes_key_and_config_to_api(create):
    oa.call_open_ai("list files", "/bin/bash", CONFIG)
    create.client_class.assert_called_once_with(api_key="test-key")
    kwargs = create.call_args.kwargs
    assert kwargs["model"] == CONFIG["model"]
    assert kwargs["temperature"] == CONFIG["temperature"]
    assert kwargs["max_completion_tokens"] == CONFIG["max_completion_tokens"]


def test_call_open_ai_omits_unset_optional_settings(create):
    oa.call_open_ai("list files", "/bin/bash", {"model": "m"})
    assert set(create.call_args.kwargs) == {"model", "messages"}


def test_call_open_ai_sends_reasoning_effort_when_set(create):
    oa.call_open_ai("list files", "/bin/bash", {"model": "m", "reasoning_effort": "medium"})
    assert create.call_args.kwargs["reasoning_effort"] == "medium"


def test_example_config_sends_no_temperature(create):
    """The default model rejects requests that set a temperature."""
    with open(os.path.join(ROOT, "config.yaml.example")) as file:
        oa.call_open_ai("list files", "/bin/bash", yaml.safe_load(file))
    assert set(create.call_args.kwargs) == {"model", "messages", "reasoning_effort", "max_completion_tokens"}


def test_call_open_ai_sends_system_prompt_and_question_separately(create):
    with mock.patch.object(oa, "get_os_friendly_name", return_value="Linux/Test"):
        oa.call_open_ai("list files", "/bin/zsh", CONFIG)
    system, user = create.call_args.kwargs["messages"]
    assert system["role"] == "system"
    assert "/bin/zsh command translation engine on Linux/Test" in system["content"]
    assert user == {"role": "user", "content": "list files?"}


def test_call_open_ai_reports_api_error_without_traceback(create, capsys):
    create.side_effect = _api_error(oa.openai.AuthenticationError, 401, message="Your API key has expired")
    with pytest.raises(SystemExit) as exc:
        oa.call_open_ai("list files", "/bin/bash", CONFIG)
    assert exc.value.code == -1
    assert "Failed: OpenAI API error: Your API key has expired" in capsys.readouterr().out


@pytest.mark.parametrize("error_class, status, body, hint", [
    ("NotFoundError", 404, {"code": "model_not_found"}, "Check 'model' in config.yaml"),
    ("BadRequestError", 400, {"param": "temperature"}, "Check 'temperature' in config.yaml"),
    ("BadRequestError", 400, {"param": "reasoning_effort"}, "Check 'reasoning_effort' in config.yaml"),
])
def test_call_open_ai_points_at_rejected_setting(create, capsys, error_class, status, body, hint):
    create.side_effect = _api_error(getattr(oa.openai, error_class), status, **body)
    with pytest.raises(SystemExit):
        oa.call_open_ai("list files", "/bin/bash", CONFIG)
    assert hint in capsys.readouterr().out


def test_call_open_ai_rejects_cut_off_reply(create, capsys):
    create.return_value = _fake_response("rm -rf /tmp/some", finish_reason="length")
    with pytest.raises(SystemExit) as exc:
        oa.call_open_ai("list files", "/bin/bash", CONFIG)
    assert exc.value.code == -1
    assert "cut off at the max_completion_tokens limit (500)" in capsys.readouterr().out
