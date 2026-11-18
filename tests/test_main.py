import os
import runpy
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

def test_print_usage_shows_header_and_options(monkeypatch, capsys):
    monkeypatch.setattr(main, "config", CONFIG, raising=False)
    main.print_usage()
    out = capsys.readouterr().out
    assert "chat-cli v" + app.__version__ in out
    assert "-a, --ask" in out
    assert "chat" in out and "clio" in out


def test_print_usage_shows_config_values(monkeypatch, capsys):
    monkeypatch.setattr(main, "config", CONFIG, raising=False)
    main.print_usage()
    out = capsys.readouterr().out
    assert "* Model        : gpt-3.5-turbo" in out
    assert "* Temperature  : 0" in out
    assert "* Max. Tokens  : 500" in out
    assert "* Safety       : On" in out


def test_print_usage_safety_off(monkeypatch, capsys):
    monkeypatch.setattr(main, "config", {**CONFIG, "safety": False}, raising=False)
    main.print_usage()
    assert "* Safety       : Off" in capsys.readouterr().out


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


def test_read_config_missing_file_raises():
    with mock.patch("builtins.open", side_effect=FileNotFoundError):
        with pytest.raises(FileNotFoundError):
            main.read_config()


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


def test_main_defaults_to_powershell_without_shell_env():
    with mock.patch.dict(os.environ, {}, clear=True):
        mocks = {
            "set_api_key": mock.patch("app.utils.openai.set_api_key"),
            "call_open_ai": mock.patch("app.utils.openai.call_open_ai", return_value="dir"),
            "check_for_issue": mock.patch("app.utils.formatting.check_for_issue"),
            "check_for_markdown": mock.patch("app.utils.formatting.check_for_markdown"),
            "display": mock.patch(
                "app.utils.formatting.display_response_command_and_prompt_user_input",
                return_value="Y",
            ),
            "evaluate_input": mock.patch("app.utils.formatting.evaluate_input"),
            "safe_load": mock.patch("yaml.safe_load", return_value=CONFIG),
            "open": mock.patch("builtins.open", mock.mock_open(read_data="")),
        }
        started = {name: p.start() for name, p in mocks.items()}
        try:
            with mock.patch.object(sys, "argv", ["main.py", "list", "files"]):
                runpy.run_path(MAIN_PATH, run_name="__main__")
        finally:
            for p in mocks.values():
                p.stop()
    started["call_open_ai"].assert_called_once_with("list files", "powershell.exe", CONFIG)
