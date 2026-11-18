import os
import shutil
import subprocess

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
    (src / "config.yaml").write_text("model: test\n")
    return src, home


def _run(src, home, shell):
    env = {**os.environ, "HOME": str(home), "SHELL": shell}
    return subprocess.run(["bash", SETUP], cwd=src, env=env, capture_output=True, text=True)


def test_setup_copies_files_and_makes_main_executable(sandbox):
    src, home = sandbox
    result = _run(src, home, "/bin/sh")
    assert result.returncode == 0
    target = home / "chat-cli"
    for name in ("main.py", "config.yaml", "app/utils/formatting.py",
                 "app/utils/openai.py", "app/utils/clio_prompt.txt"):
        assert (target / name).exists(), name
    assert os.access(target / "main.py", os.X_OK)
    assert "Setup Complete! Successfully installed chat-cli v" + app.__version__ in result.stdout


def test_setup_adds_aliases_for_zsh(sandbox):
    src, home = sandbox
    (home / ".zshrc").write_text("")
    _run(src, home, "/bin/zsh")
    rc = (home / ".zshrc").read_text()
    assert f"alias chat={home}/chat-cli/main.py" in rc
    assert f"alias clio={home}/chat-cli/main.py" in rc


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
