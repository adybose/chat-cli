"""Consistency checks on the repo's own files (no code is executed against OpenAI)."""
import os
import re

import pytest
import yaml

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

# Requirement name -> module name, where they differ
MODULES = {"pyyaml": "yaml", "python-dotenv": "dotenv"}


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _requirements():
    """Map each requirement's name to its version specifier."""
    lines = [line.strip() for line in _read("requirements.txt").splitlines()]
    matches = [re.match(r"([A-Za-z0-9_.-]+)(.*)", line) for line in lines if line and not line.startswith("#")]
    return {m.group(1).lower(): m.group(2).replace(" ", "") for m in matches}


def _imported_modules():
    sources = _read("main.py") + _read("app", "utils", "openai.py") + _read("app", "utils", "formatting.py")
    return set(re.findall(r"^\s*(?:import|from) (\w+)", sources, re.M))


def test_config_example_has_the_documented_defaults():
    cfg = yaml.safe_load(_read("config.yaml.example"))
    assert cfg["model"] == "gpt-6.2-sol"
    assert cfg["reasoning_effort"] == "medium"
    assert cfg["max_completion_tokens"] == 4000
    assert cfg["safety"] is True
    assert "openai_api_key" in cfg


def test_system_prompt_has_shell_and_os_placeholders():
    text = _read("app", "utils", "system_prompt.txt")
    assert "{shell}" in text and "{os}" in text


def test_main_py_has_shebang_and_is_executable():
    assert _read("main.py").startswith("#!/usr/bin/env python3")
    assert os.access(os.path.join(ROOT, "main.py"), os.X_OK)


@pytest.mark.parametrize("module, requirement", [
    ("yaml", "pyyaml"),
    ("colorama", "colorama"),
    ("termcolor", "termcolor"),
    ("pyperclip", "pyperclip"),
    ("dotenv", "python-dotenv"),
    ("distro", "distro"),
    ("openai", "openai"),
])
def test_every_third_party_import_is_in_requirements(module, requirement):
    assert module in _imported_modules()
    assert requirement in _requirements()


def test_every_requirement_is_imported():
    unused = {name for name in _requirements() if MODULES.get(name, name) not in _imported_modules()}
    assert not unused


def test_requirements_need_the_openai_client_api():
    """openai.OpenAI(...) only exists in openai>=1."""
    assert re.match(r">=[1-9]", _requirements()["openai"])
