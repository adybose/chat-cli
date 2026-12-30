from unittest import mock

import pytest

from app.utils import formatting as fmt


CONFIG_SAFE = {"safety": True, "model": "m", "temperature": 0, "max_completion_tokens": 10}
CONFIG_UNSAFE = {"safety": False, "model": "m", "temperature": 0, "max_completion_tokens": 10}


# ---------- check_for_issue ----------

@pytest.mark.parametrize("response", [
    "Sorry, I can't do that",
    "I'm sorry, that is not possible",
    "I'm not sure",
    "I am unable to help",
    "I\u2019m sorry, that is not possible",
])
def test_check_for_issue_exits_on_apology(response, capsys):
    with pytest.raises(SystemExit) as exc:
        fmt.check_for_issue(response)
    assert exc.value.code == -1
    assert "Failed: " + response in capsys.readouterr().out


@pytest.mark.parametrize("response", ["sorry, no", "i'm sorry"])
def test_check_for_issue_is_case_insensitive(response):
    # The response is lowercased, so lowercase apologies should also be caught.
    with pytest.raises(SystemExit):
        fmt.check_for_issue(response)


@pytest.mark.parametrize("response", ["", "   ", "\n"])
def test_check_for_issue_exits_on_empty_response(response, capsys):
    with pytest.raises(SystemExit) as exc:
        fmt.check_for_issue(response)
    assert exc.value.code == -1
    assert "empty response" in capsys.readouterr().out


@pytest.mark.parametrize("response", ["ls -la", "echo Sorry", "date"])
def test_check_for_issue_passes_valid_commands(response):
    assert fmt.check_for_issue(response) is None


# ---------- check_for_markdown ----------

def test_check_for_markdown_exits_on_code_fence(capsys):
    response = "```bash\nls -la\n```"
    with pytest.raises(SystemExit) as exc:
        fmt.check_for_markdown(response)
    assert exc.value.code == -1
    out = capsys.readouterr().out
    assert "contains markdown" in out
    assert response in out


def test_check_for_markdown_passes_plain_command():
    assert fmt.check_for_markdown("ls -la") is None


def test_check_for_markdown_detects_fence_at_start():
    with pytest.raises(SystemExit):
        fmt.check_for_markdown("```ls```")


def test_check_for_markdown_ignores_inline_backticks():
    assert fmt.check_for_markdown("echo `date`") is None


# ---------- missing_posix_display ----------

def test_missing_posix_display_true_when_empty():
    with mock.patch.object(fmt.subprocess, "check_output", return_value=b"\n") as co:
        assert fmt.missing_posix_display() is True
    co.assert_called_once_with("echo $DISPLAY", shell=True)


def test_missing_posix_display_false_when_set():
    with mock.patch.object(fmt.subprocess, "check_output", return_value=b":0\n"):
        assert fmt.missing_posix_display() is False


# ---------- evaluate_input ----------

@pytest.mark.parametrize("user_input", ["Y", "y", ""])
def test_evaluate_input_runs_command_on_unix(user_input):
    with mock.patch.object(fmt.subprocess, "run") as run:
        fmt.evaluate_input(user_input, "ls", "/bin/bash", CONFIG_SAFE)
    run.assert_called_once_with(["/bin/bash", "-c", "ls"], shell=False)


def test_evaluate_input_runs_command_on_powershell():
    with mock.patch.object(fmt.subprocess, "run") as run:
        fmt.evaluate_input("Y", "dir", "powershell.exe", CONFIG_SAFE)
    run.assert_called_once_with(["powershell.exe", "/c", "dir"], shell=False)


@pytest.mark.parametrize("user_input", ["n", "N", "x"])
def test_evaluate_input_does_nothing_otherwise(user_input):
    with mock.patch.object(fmt.subprocess, "run") as run, \
         mock.patch.object(fmt.pyperclip, "copy") as copy, \
         mock.patch.object(fmt, "call_open_ai") as ai:
        fmt.evaluate_input(user_input, "ls", "/bin/bash", CONFIG_SAFE)
    run.assert_not_called()
    copy.assert_not_called()
    ai.assert_not_called()


@pytest.mark.parametrize("user_input", ["yes", " y", "Yes"])
def test_evaluate_input_only_exact_y_runs(user_input):
    with mock.patch.object(fmt.subprocess, "run") as run:
        fmt.evaluate_input(user_input, "ls", "/bin/bash", CONFIG_SAFE)
    run.assert_not_called()


@pytest.mark.parametrize("user_input", ["c", "C"])
def test_evaluate_input_copies_to_clipboard(user_input, capsys):
    with mock.patch.object(fmt, "missing_posix_display", return_value=False), \
         mock.patch.object(fmt.pyperclip, "copy") as copy:
        fmt.evaluate_input(user_input, "ls -la", "/bin/bash", CONFIG_SAFE)
    copy.assert_called_once_with("ls -la")
    assert "Copied Command ls -la to clipboard" in capsys.readouterr().out


def test_evaluate_input_copy_skipped_without_display():
    with mock.patch.object(fmt.os, "name", "posix"), \
         mock.patch.object(fmt.sys, "platform", "linux"), \
         mock.patch.object(fmt, "missing_posix_display", return_value=True), \
         mock.patch.object(fmt.pyperclip, "copy") as copy:
        assert fmt.evaluate_input("c", "ls", "/bin/bash", CONFIG_SAFE) is None
    copy.assert_not_called()


@pytest.mark.parametrize("user_input", ["m", "M"])
def test_evaluate_input_modify_reprompts_and_recurses(user_input):
    with mock.patch("builtins.input", return_value="list hidden files"), \
         mock.patch.object(fmt, "call_open_ai", return_value="ls -a") as ai, \
         mock.patch.object(fmt, "check_for_issue") as issue, \
         mock.patch.object(fmt, "check_for_markdown") as md, \
         mock.patch.object(fmt, "display_response_command_and_prompt_user_input", return_value="Y") as disp, \
         mock.patch.object(fmt.subprocess, "run") as run:
        fmt.evaluate_input(user_input, "ls", "/bin/bash", CONFIG_SAFE, ask_flag=True)

    ai.assert_called_once_with("list hidden files", "/bin/bash", CONFIG_SAFE)
    issue.assert_called_once_with("ls -a")
    md.assert_called_once_with("ls -a")
    disp.assert_called_once_with("ls -a", CONFIG_SAFE, True)
    run.assert_called_once_with(["/bin/bash", "-c", "ls -a"], shell=False)


def test_evaluate_input_modify_with_empty_prompt_exits(capsys):
    # Uses the real call_open_ai, which exits before any API call on an empty prompt.
    with mock.patch("builtins.input", return_value=""):
        with pytest.raises(SystemExit) as exc:
            fmt.evaluate_input("m", "ls", "/bin/bash", CONFIG_SAFE)
    assert exc.value.code == -1
    assert "No user prompt specified." in capsys.readouterr().out


# ---------- display_response_command_and_prompt_user_input ----------

def test_display_prints_command(capsys):
    fmt.display_response_command_and_prompt_user_input("ls -la", CONFIG_UNSAFE)
    assert "Command: " in capsys.readouterr().out


def test_display_safety_off_returns_y_without_prompt():
    with mock.patch("builtins.input") as inp:
        result = fmt.display_response_command_and_prompt_user_input("ls", CONFIG_UNSAFE)
    assert result == "Y"
    inp.assert_not_called()


def test_display_safety_on_prompts_user(capsys):
    with mock.patch.object(fmt, "missing_posix_display", return_value=False), \
         mock.patch("builtins.input", return_value="n"):
        result = fmt.display_response_command_and_prompt_user_input("ls", CONFIG_SAFE)
    assert result == "n"
    assert "[c]opy to clipboard" in capsys.readouterr().out


def test_display_ask_flag_overrides_safety_off():
    with mock.patch.object(fmt, "missing_posix_display", return_value=False), \
         mock.patch("builtins.input", return_value="m"):
        result = fmt.display_response_command_and_prompt_user_input("ls", CONFIG_UNSAFE, ask_flag=True)
    assert result == "m"


def test_display_hides_copy_option_without_display(capsys):
    with mock.patch.object(fmt.os, "name", "posix"), \
         mock.patch.object(fmt.sys, "platform", "linux"), \
         mock.patch.object(fmt, "missing_posix_display", return_value=True), \
         mock.patch("builtins.input", return_value="y"):
        fmt.display_response_command_and_prompt_user_input("ls", CONFIG_SAFE)
    out = capsys.readouterr().out
    assert "[c]opy" not in out
    assert "Execute command? [Y]es [n]o [m]odify ==> " in out


@pytest.mark.parametrize("config", [None, {}, {"safety": None}])
def test_display_keeps_safety_on_when_not_configured(config):
    with mock.patch("builtins.input", return_value="n") as inp:
        assert fmt.display_response_command_and_prompt_user_input("ls", config) == "n"
    inp.assert_called_once()


def test_display_safety_zero_behaves_like_false():
    with mock.patch("builtins.input") as inp:
        assert fmt.display_response_command_and_prompt_user_input("ls", {**CONFIG_SAFE, "safety": 0}) == "Y"
    inp.assert_not_called()


# ---------- clipboard ----------

def test_evaluate_input_copy_on_windows_skips_display_check():
    with mock.patch.object(fmt.os, "name", "nt"), \
         mock.patch.object(fmt, "missing_posix_display", side_effect=AssertionError("not on Windows")), \
         mock.patch.object(fmt.pyperclip, "copy") as copy:
        fmt.evaluate_input("c", "dir", "powershell.exe", CONFIG_SAFE)
    copy.assert_called_once_with("dir")


def test_clipboard_is_available_on_macos_without_display():
    with mock.patch.object(fmt.os, "name", "posix"), \
         mock.patch.object(fmt.sys, "platform", "darwin"), \
         mock.patch.object(fmt, "missing_posix_display", return_value=True):
        assert fmt.clipboard_unavailable() is False


def test_evaluate_input_reports_missing_clipboard_mechanism(capsys):
    with mock.patch.object(fmt, "clipboard_unavailable", return_value=False), \
         mock.patch.object(fmt.pyperclip, "copy", side_effect=fmt.pyperclip.PyperclipException):
        fmt.evaluate_input("c", "ls", "/bin/bash", CONFIG_SAFE)
    out = capsys.readouterr().out
    assert "could not find a clipboard mechanism" in out
    assert "Copied Command" not in out
