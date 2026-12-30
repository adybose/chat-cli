import os
import runpy
import shutil
import subprocess
import sys
from unittest import mock

import pytest

import app
import main

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MAIN_PATH = os.path.join(ROOT, "main.py")

CONFIG = {
    "model": "gpt-3.5-turbo",
    "temperature": 0,
    "max_completion_tokens": 500,
    "safety": True,
    "openai_api_key": "k",
}


# ---------- print_usage ----------

def test_print_usage_shows_header_and_options(capsys):
    main.print_usage(CONFIG)
    out = capsys.readouterr().out
    assert "chat-cli v" + app.__version__ in out
    assert "-a, --ask" in out
    assert "-h, --help" in out
    assert "-v, --version" in out
    assert "chat" in out and "clio" in out


def test_print_usage_shows_config_values(capsys):
    main.print_usage(CONFIG)
    out = capsys.readouterr().out
    assert "* Model        : gpt-3.5-turbo" in out
    assert "* Temperature  : 0" in out
    assert "* Max. Tokens  : 500" in out
    assert "* Safety       : On" in out


def test_print_usage_shows_reasoning_effort(capsys):
    main.print_usage({**CONFIG, "reasoning_effort": "medium"})
    assert "* Effort       : medium" in capsys.readouterr().out


def test_print_usage_safety_off(capsys):
    main.print_usage({**CONFIG, "safety": False})
    assert "* Safety       : Off" in capsys.readouterr().out


def test_print_usage_without_optional_settings(capsys):
    main.print_usage({"model": "m"})
    out = capsys.readouterr().out
    assert "* Effort       : API default" in out
    assert "* Temperature  : API default" in out
    assert "* Max. Tokens  : API default" in out
    assert "* Safety       : On" in out


def test_version_is_semver():
    import re
    assert re.fullmatch(r"\d+\.\d+\.\d+", app.__version__)


def test_importing_main_hides_urllib3_openssl_warning():
    result = subprocess.run([sys.executable, "-c", "import main"], cwd=ROOT,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "NotOpenSSLWarning" not in result.stderr


# ---------- read_config ----------

def test_read_config_loads_yaml_next_to_main():
    m = mock.mock_open(read_data="model: gpt-4\ntemperature: 0.5\n")
    with mock.patch("builtins.open", m):
        cfg = main.read_config()
    assert cfg == {"model": "gpt-4", "temperature": 0.5}
    path = m.call_args[0][0]
    assert path == os.path.join(ROOT, "config.yaml")


def test_read_config_missing_file_exits(capsys):
    with mock.patch("builtins.open", side_effect=FileNotFoundError):
        with pytest.raises(SystemExit) as exc:
            main.read_config()
    assert exc.value.code == -1
    assert "config.yaml.example" in capsys.readouterr().out


@pytest.mark.parametrize("content, message", [
    ("", "empty or invalid"),
    ("just text", "empty or invalid"),
    ("safety: true", "'model' is not set"),
    ("model: [", "not valid YAML"),
])
def test_read_config_unusable_file_exits(content, message, capsys):
    with mock.patch("builtins.open", mock.mock_open(read_data=content)):
        with pytest.raises(SystemExit) as exc:
            main.read_config()
    assert exc.value.code == -1
    assert message in capsys.readouterr().out


# ---------- get_shell ----------

@pytest.mark.parametrize("env, os_name, expected", [
    ({"SHELL": "/bin/zsh"}, "posix", "/bin/zsh"),
    ({}, "posix", "/bin/sh"),
    ({}, "nt", "powershell.exe"),
])
def test_get_shell(env, os_name, expected):
    with mock.patch.dict(os.environ, env, clear=True), mock.patch.object(main.os, "name", os_name):
        assert main.get_shell() == expected


# ---------- __main__ entry point ----------

def _run_main(argv, user_input="Y", response="ls -la", shell="/bin/bash"):
    """Execute main.py as a script with all side effects mocked out."""
    mocks = {
        "set_api_key": mock.patch("app.utils.openai.set_api_key"),
        "call_open_ai": mock.patch("app.utils.openai.call_open_ai", return_value=response),
        "check_for_issue": mock.patch("app.utils.formatting.check_for_issue"),
        "check_for_markdown": mock.patch("app.utils.formatting.check_for_markdown"),
        "display": mock.patch(
            "app.utils.formatting.display_response_command_and_prompt_user_input",
            return_value=user_input,
        ),
        "evaluate_input": mock.patch("app.utils.formatting.evaluate_input"),
        "safe_load": mock.patch("yaml.safe_load", return_value=CONFIG),
        "open": mock.patch("builtins.open", mock.mock_open(read_data="")),
    }
    started = {name: p.start() for name, p in mocks.items()}
    try:
        with mock.patch.object(sys, "argv", ["main.py"] + argv), \
             mock.patch.dict(os.environ, {"SHELL": shell}):
            runpy.run_path(MAIN_PATH, run_name="__main__")
    finally:
        for p in mocks.values():
            p.stop()
    return started


def test_main_without_args_prints_usage_and_exits(capsys):
    with pytest.raises(SystemExit) as exc:
        _run_main([])
    assert exc.value.code == -1
    assert "Usage:" in capsys.readouterr().out


def test_main_joins_args_into_prompt():
    m = _run_main(["list", "all", "files"])
    m["call_open_ai"].assert_called_once_with("list all files", "/bin/bash", CONFIG)


def test_main_sets_api_key_from_config():
    m = _run_main(["date"])
    m["set_api_key"].assert_called_once_with(CONFIG)


def test_main_runs_full_pipeline():
    m = _run_main(["list", "files"], user_input="Y", response="ls")
    m["check_for_issue"].assert_called_once_with("ls")
    m["check_for_markdown"].assert_called_once_with("ls")
    m["display"].assert_called_once_with("ls", CONFIG, False)
    m["evaluate_input"].assert_called_once_with("Y", "ls", "/bin/bash", CONFIG, False)


@pytest.mark.parametrize("flag", ["-a", "--ask"])
def test_main_ask_flag(flag):
    m = _run_main([flag, "show", "time"])
    m["call_open_ai"].assert_called_once_with("show time", "/bin/bash", CONFIG)
    assert m["display"].call_args[0][2] is True
    assert m["evaluate_input"].call_args[0][4] is True


def test_main_ask_flag_without_prompt_exits_before_api_call(capsys):
    # Real call_open_ai: it exits on the empty prompt; the conftest guard proves no API call is made.
    with mock.patch.object(sys, "argv", ["main.py", "-a"]), \
         mock.patch.object(main, "read_config", return_value=CONFIG):
        with pytest.raises(SystemExit) as exc:
            main.main()
    assert exc.value.code == -1
    assert "No user prompt specified." in capsys.readouterr().out


@pytest.mark.parametrize("flag", ["-v", "--version"])
def test_version_needs_no_config_key_or_request(flag, tmp_path):
    """Run a real copy without config.yaml and .env, the way an installed alias does."""
    shutil.copy(MAIN_PATH, tmp_path)
    shutil.copytree(os.path.join(ROOT, "app"), tmp_path / "app")
    result = subprocess.run([sys.executable, str(tmp_path / "main.py"), flag], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert result.stdout == f"chat-cli v{app.__version__}\n"


@pytest.mark.parametrize("flag", ["-h", "--help"])
def test_help_prints_usage_without_request(flag, capsys):
    with mock.patch.object(sys, "argv", ["main.py", flag]), \
         mock.patch.object(main, "read_config", return_value=CONFIG), \
         mock.patch.object(main, "call_open_ai") as call:
        with pytest.raises(SystemExit) as exc:
            main.main()
    assert exc.value.code == 0
    assert "Usage:" in capsys.readouterr().out
    call.assert_not_called()


def test_flags_inside_a_prompt_are_part_of_the_question():
    m = _run_main(["what", "does", "git", "--version", "do"])
    m["call_open_ai"].assert_called_once_with("what does git --version do", "/bin/bash", CONFIG)


@pytest.mark.parametrize("error, code", [(KeyboardInterrupt, 130), (EOFError, -1)])
def test_interrupted_confirmation_exits_quietly(error, code):
    with mock.patch.object(sys, "argv", ["main.py", "date"]), \
         mock.patch.object(main, "read_config", return_value=CONFIG), \
         mock.patch.object(main, "set_api_key"), \
         mock.patch.object(main, "call_open_ai", return_value="date"), \
         mock.patch("builtins.input", side_effect=error), \
         mock.patch.object(main, "evaluate_input") as evaluate:
        with pytest.raises(SystemExit) as exc:
            main.main()
    assert exc.value.code == code
    evaluate.assert_not_called()
