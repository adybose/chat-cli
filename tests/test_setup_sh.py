import os
import shutil
import subprocess
import sys

import pytest

import app

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SETUP = os.path.join(ROOT, "setup.sh")

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="bash not available")


@pytest.fixture
def sandbox(tmp_path):
    """A copy of the repo files setup.sh needs, plus a fake HOME."""
    src = tmp_path / "src"
    home = tmp_path / "home"
    src.mkdir()
    home.mkdir()
    shutil.copy(os.path.join(ROOT, "main.py"), src / "main.py")
    shutil.copytree(os.path.join(ROOT, "app"), src / "app")
    shutil.copy(os.path.join(ROOT, "config.yaml.example"), src / "config.yaml.example")
    (src / "config.yaml").write_text("model: test\n")
    return src, home


def _run(src, home, shell):
    env = {**os.environ, "HOME": str(home), "SHELL": shell}
    return subprocess.run(["bash", SETUP], cwd=src, env=env, capture_output=True, text=True)


def test_setup_script_has_valid_bash_syntax():
    result = subprocess.run(["bash", "-n", SETUP], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


def test_setup_copies_files_and_makes_main_executable(sandbox):
    src, home = sandbox
    result = _run(src, home, "/bin/sh")
    assert result.returncode == 0
    target = home / "chat-cli"
    for name in ("main.py", "config.yaml", "app/utils/formatting.py",
                 "app/utils/openai.py", "app/utils/system_prompt.txt"):
        assert (target / name).exists(), name
    assert os.access(target / "main.py", os.X_OK)
    assert "Setup Complete! Successfully installed chat-cli v" + app.__version__ in result.stdout


def test_setup_adds_aliases_for_zsh(sandbox):
    src, home = sandbox
    (home / ".zshrc").write_text("")
    _run(src, home, "/bin/zsh")
    rc = (home / ".zshrc").read_text()
    python = shutil.which("python3")
    assert f"alias chat=\"'{python}' '{home}/chat-cli/main.py'\"" in rc
    assert f"alias clio=\"'{python}' '{home}/chat-cli/main.py'\"" in rc


def test_setup_adds_aliases_for_bash(sandbox):
    src, home = sandbox
    (home / ".bash_aliases").write_text("")
    _run(src, home, "/bin/bash")
    rc = (home / ".bash_aliases").read_text()
    assert "alias chat=" in rc
    assert "alias clio=" in rc


def test_setup_is_idempotent_for_aliases(sandbox):
    src, home = sandbox
    (home / ".zshrc").write_text("")
    _run(src, home, "/bin/zsh")
    result = _run(src, home, "/bin/zsh")
    rc = (home / ".zshrc").read_text()
    assert rc.count("alias chat=") == 1
    assert rc.count("alias clio=") == 1
    assert "alias chat already created" in result.stdout


def test_setup_other_shell_prints_manual_instructions(sandbox):
    src, home = sandbox
    result = _run(src, home, "/usr/bin/fish")
    assert "Shell was not bash or zsh" in result.stdout
    assert not (home / ".zshrc").exists()
    assert not (home / ".bash_aliases").exists()


def test_setup_copies_env_file_when_present(sandbox):
    src, home = sandbox
    (src / ".env").write_text("OPENAI_API_KEY=test\n")
    _run(src, home, "/bin/sh")
    copied = home / "chat-cli" / ".env"
    assert copied.read_text() == "OPENAI_API_KEY=test\n"
    assert oct(copied.stat().st_mode & 0o777) == "0o600"


def test_setup_skips_env_file_when_absent(sandbox):
    src, home = sandbox
    result = _run(src, home, "/bin/sh")
    assert result.returncode == 0
    assert not (home / "chat-cli" / ".env").exists()


def test_setup_prefers_the_repo_virtual_environment(sandbox):
    src, home = sandbox
    python = src / "chatclienv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.write_text("#!/bin/sh\n")
    python.chmod(0o755)
    _run(src, home, "/bin/zsh")
    assert f"alias chat=\"'{python}' " in (home / ".zshrc").read_text()


def test_setup_updates_stale_aliases_and_keeps_the_rest(sandbox):
    src, home = sandbox
    rc_file = home / ".zshrc"
    rc_file.write_text("export A=1\n"
                       "alias chat=/old/chat-cli/main.py\n"
                       'alias clio="/old/python $HOME/chat-cli/main.py"\n'
                       "export B='$x \\n'")
    result = _run(src, home, "/bin/zsh")
    lines = rc_file.read_text().splitlines()
    assert lines[:2] == ["export A=1", "export B='$x \\n'"]
    assert [line.split("=")[0] for line in lines[2:]] == ["alias chat", "alias clio"]
    assert "/old/" not in rc_file.read_text()
    assert "alias chat updated" in result.stdout


def test_setup_leaves_unrelated_alias_alone(sandbox):
    src, home = sandbox
    (home / ".zshrc").write_text("alias chat=irssi")  # no trailing newline
    result = _run(src, home, "/bin/zsh")
    lines = (home / ".zshrc").read_text().splitlines()
    assert lines[0] == "alias chat=irssi"
    assert len(lines) == 2 and lines[1].startswith("alias clio=")
    assert "already has a different alias chat" in result.stdout


def test_setup_matches_shell_by_name_and_creates_rc_file(sandbox):
    src, home = sandbox
    result = _run(src, home, "/usr/bin/bash")
    assert "alias chat=" in (home / ".bash_aliases").read_text()
    assert result.stderr == ""


def test_setup_removes_files_dropped_from_the_repo(sandbox):
    src, home = sandbox
    stale = home / "chat-cli" / "app" / "utils" / "old_prompt.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("old")
    _run(src, home, "/bin/sh")
    assert not stale.exists()


def test_setup_without_config_installs_example_once(sandbox):
    src, home = sandbox
    (src / "config.yaml").unlink()
    _run(src, home, "/bin/sh")
    installed = home / "chat-cli" / "config.yaml"
    assert installed.read_text() == (src / "config.yaml.example").read_text()
    installed.write_text("model: mine\n")
    _run(src, home, "/bin/sh")
    assert installed.read_text() == "model: mine\n"


def test_setup_outside_the_repo_fails(tmp_path):
    result = _run(tmp_path, tmp_path, "/bin/zsh")
    assert result.returncode != 0
    assert not (tmp_path / "chat-cli").exists()


@pytest.mark.parametrize("shell", ["bash", "zsh"])
def test_alias_works_after_sourcing_setup(sandbox, shell):
    if shutil.which(shell) is None:
        pytest.skip(f"{shell} not available")
    src, home = sandbox
    env = {**os.environ, "HOME": str(home), "SHELL": f"/bin/{shell}",
           "PATH": os.path.dirname(sys.executable) + os.pathsep + os.environ["PATH"]}
    rc = {"bash": ".bash_aliases", "zsh": ".zshrc"}[shell]
    script = f"source '{SETUP}' >/dev/null || exit 1\n. ~/{rc}\neval 'chat --version'\neval 'clio --version'\n"
    if shell == "bash":
        script = "shopt -s expand_aliases\n" + script
    result = subprocess.run([shell, "-c", script], cwd=src, env=env, capture_output=True, text=True)
    assert result.stdout == f"chat-cli v{app.__version__}\n" * 2, result.stderr
