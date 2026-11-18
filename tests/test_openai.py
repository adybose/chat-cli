from unittest import mock

import pytest

from app.utils import openai as oa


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


def test_set_api_key_missing_everywhere_raises(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with mock.patch.object(oa.dotenv, "load_dotenv"):
        with pytest.raises(KeyError):
            oa.set_api_key({})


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


# ---------- get_full_prompt ----------

TEMPLATE = "You run {shell} on {os}. Question: "


def _patch_template(template=TEMPLATE):
    return mock.patch("builtins.open", mock.mock_open(read_data=template))


def test_full_prompt_substitutes_shell_and_os():
    with _patch_template(), mock.patch.object(oa, "get_os_friendly_name", return_value="Darwin/macOS"):
        prompt = oa.get_full_prompt("list files", "/bin/zsh")
    assert prompt == "You run /bin/zsh on Darwin/macOS. Question: list files?"


def test_full_prompt_keeps_trailing_question_mark():
    with _patch_template(), mock.patch.object(oa, "get_os_friendly_name", return_value="X"):
        prompt = oa.get_full_prompt("what time is it?", "/bin/bash")
    assert prompt.endswith("it?")
    assert not prompt.endswith("??")


def test_full_prompt_keeps_trailing_period():
    with _patch_template(), mock.patch.object(oa, "get_os_friendly_name", return_value="X"):
        prompt = oa.get_full_prompt("show disk usage.", "/bin/bash")
    assert prompt.endswith("usage.")


def test_full_prompt_reads_clio_prompt_next_to_module():
    m = mock.mock_open(read_data=TEMPLATE)
    with mock.patch("builtins.open", m), mock.patch.object(oa, "get_os_friendly_name", return_value="X"):
        oa.get_full_prompt("hi", "/bin/bash")
    path = m.call_args[0][0]
    assert path.endswith("clio_prompt.txt")


def test_full_prompt_with_real_template_file():
    with mock.patch.object(oa, "get_os_friendly_name", return_value="Linux/Test"):
        prompt = oa.get_full_prompt("list files", "/bin/bash")
    assert "{shell}" not in prompt
    assert "{os}" not in prompt
    assert prompt.endswith("list files?")


# ---------- get_system_prompt ----------

def test_system_prompt_substitutes_and_strips():
    with _patch_template(), mock.patch.object(oa, "get_os_friendly_name", return_value="Darwin/macOS"):
        assert oa.get_system_prompt("/bin/zsh") == "You run /bin/zsh on Darwin/macOS. Question:"


def test_system_prompt_from_real_clio_prompt_file():
    with mock.patch.object(oa, "get_os_friendly_name", return_value="Linux/Test"):
        system = oa.get_system_prompt("/bin/bash")
    assert "{shell}" not in system and "{os}" not in system
    assert "/bin/bash command translation engine on Linux/Test" in system


# ---------- format_question ----------

@pytest.mark.parametrize("text, expected", [
    ("list files", "list files?"),
    ("what time is it?", "what time is it?"),
    ("show disk usage.", "show disk usage."),
])
def test_format_question(text, expected):
    assert oa.format_question(text) == expected


# ---------- call_open_ai ----------

def _fake_response(content):
    resp = mock.MagicMock()
    resp.choices[0].message.content = content
    return resp


def test_call_open_ai_empty_query_exits(capsys):
    with pytest.raises(SystemExit) as exc:
        oa.call_open_ai("", "/bin/bash", CONFIG)
    assert exc.value.code == -1
    assert "No user prompt specified." in capsys.readouterr().out


def test_call_open_ai_returns_stripped_content():
    with mock.patch.object(oa, "get_system_prompt", return_value="rules"), \
         mock.patch.object(oa, "openai") as fake_openai:
        fake_openai.ChatCompletion.create.return_value = _fake_response("  ls -la \n")
        assert oa.call_open_ai("list files", "/bin/bash", CONFIG) == "ls -la"


def test_call_open_ai_passes_config_to_api():
    with mock.patch.object(oa, "get_system_prompt", return_value="rules"), \
         mock.patch.object(oa, "openai") as fake_openai:
        fake_openai.ChatCompletion.create.return_value = _fake_response("ls")
        oa.call_open_ai("list files", "/bin/bash", CONFIG)

    kwargs = fake_openai.ChatCompletion.create.call_args.kwargs
    assert kwargs["model"] == CONFIG["model"]
    assert kwargs["temperature"] == CONFIG["temperature"]
    assert kwargs["max_completion_tokens"] == CONFIG["max_completion_tokens"]
    roles = [m["role"] for m in kwargs["messages"]]
    assert roles == ["system", "user"]
    assert kwargs["messages"][0]["content"] == "rules"
    assert kwargs["messages"][1]["content"] == "list files?"


def test_call_open_ai_builds_prompt_from_query_and_shell():
    with mock.patch.object(oa, "get_system_prompt", return_value="rules") as gsp, \
         mock.patch.object(oa, "openai") as fake_openai:
        fake_openai.ChatCompletion.create.return_value = _fake_response("ls")
        oa.call_open_ai("list files", "/bin/zsh", CONFIG)
    gsp.assert_called_once_with("/bin/zsh")


def test_call_open_ai_uses_clio_prompt_as_system_prompt():
    """System message is the filled-in clio_prompt.txt; user message is only the question."""
    with mock.patch.object(oa, "get_os_friendly_name", return_value="Linux/Test"), \
         mock.patch.object(oa, "openai") as fake_openai:
        fake_openai.ChatCompletion.create.return_value = _fake_response("ls")
        oa.call_open_ai("list files", "/bin/bash", CONFIG)
    system, user = fake_openai.ChatCompletion.create.call_args.kwargs["messages"]
    assert system["role"] == "system"
    assert "translation engine" in system["content"]
    assert "{shell}" not in system["content"] and "{os}" not in system["content"]
    assert user == {"role": "user", "content": "list files?"}
