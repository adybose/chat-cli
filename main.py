#!/usr/bin/env python3

# System and Core dependencies
import os
import sys
import warnings
from typing import Any

# macOS system Python links ssl against LibreSSL; urllib3 v2 warns about it on import.
# HTTPS still works, so hide this one warning. Must run before anything imports urllib3.
warnings.filterwarnings("ignore", message="urllib3 v2 only supports OpenSSL")

# Read config
import yaml

# Formatting and colorization
import colorama
from termcolor import colored

from app import __version__
from app.utils.formatting import check_for_issue, check_for_markdown, display_response_command_and_prompt_user_input, evaluate_input
from app.utils.openai import call_open_ai, get_max_completion_tokens, set_api_key


# Directory of this file (also when it is run through an alias), which holds config.yaml
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(PROJECT_ROOT, "config.yaml")


#Enable color output on Windows using colorama
colorama.init()


# Print the usage information upon base command invocation
def print_usage(config):
    print()
    print("chat-cli v" + __version__)
    print("AI Superpowers in your Terminal >_")
    print()
    print("Usage:                   [ALIAS] [OPTION] [PROMPT]")
    print()
    print("  Aliases:")
    print("    chat                 The default alias available universally out of the box.")
    print("                         Expert in executing tasks in *nix Operating Systems")
    print("    clio                 The default Agent alias available universally out of the box.")
    print("                         Expert in executing tasks in *nix Operating Systems")
    print()
    print("  Options:")
    print("    -a, --ask            Ask the user for confirmation before executing any command.")
    print("                         Used only after the alias name and before PROMPT along with Safety config set to 'Off'")
    print("    -h, --help           Show this usage information.")
    print("    -v, --version        Show the installed version.")
    print()
    temperature = config.get("temperature")
    reasoning_effort = config.get("reasoning_effort")
    max_completion_tokens = get_max_completion_tokens(config)
    print("* Model        : " + str(config["model"]))
    print("* Effort       : " + (str(reasoning_effort) if reasoning_effort is not None else "API default"))
    print("* Temperature  : " + (str(temperature) if temperature is not None else "API default"))
    print("* Max. Tokens  : " + (str(max_completion_tokens) if max_completion_tokens is not None else "API default"))
    # Safety is only off when explicitly disabled (false/0), matching the confirmation prompt logic
    print("* Safety       : " + ("Off" if config.get("safety") == False else "On"))
    print()


def fail(message):
    print(colored("Failed: " + message, 'red'))
    sys.exit(-1)


# Read the configuration file
def read_config() -> Any:
    """
    Read config.yaml next to this file, or exit with a short message if it is unusable
    """
    try:
        with open(CONFIG_FILE, 'r', encoding="utf-8") as file:
            config = yaml.safe_load(file)
    except FileNotFoundError:
        fail(f"{CONFIG_FILE} not found. Create it from config.yaml.example")
    except yaml.YAMLError as error:
        fail(f"{CONFIG_FILE} is not valid YAML: {error}")
    if not isinstance(config, dict):
        fail(f"{CONFIG_FILE} is empty or invalid. Create it from config.yaml.example")
    if not config.get("model"):
        fail(f"'model' is not set in {CONFIG_FILE}. See config.yaml.example")
    return config


# Pick the shell that runs the generated commands
def get_shell():
    """
    Unix based SHELL from the environment (/bin/bash, /bin/zsh), otherwise
    PowerShell on Windows and /bin/sh on other systems where $SHELL is not set
    """
    return os.environ.get("SHELL") or ("powershell.exe" if os.name == "nt" else "/bin/sh")


# Main Driver Code
def main():
    """
    Entry point of the application in the inline mode
    """
    first_argument = sys.argv[1] if len(sys.argv) > 1 else None

    # Needs neither the config nor an API key
    if first_argument in ("-v", "--version"):
        print("chat-cli v" + __version__)
        sys.exit(0)

    config = read_config()

    if first_argument is None:
        # TODO: if it is a single word 'chat', open app in shell mode
        print_usage(config)
        sys.exit(-1)

    if first_argument in ("-h", "--help"):
        print_usage(config)
        sys.exit(0)

    # Safety switch via argument -a (local override of global setting)
    # Force Y/n questions before running the command
    ask_flag = first_argument in ("-a", "--ask")

    # To allow easy/natural use we don't require the input to be a
    # single string. So, the user can just type clio what is the time
    # without having to put the question between ''
    user_prompt = " ".join(sys.argv[2 if ask_flag else 1:])

    shell = get_shell()
    set_api_key(config)

    try:
        response_command = call_open_ai(user_prompt, shell, config)  # the response as shell command that comes back from OpenAI
        check_for_issue(response_command)  # exits if the response is empty or a refusal instead of a command
        check_for_markdown(response_command)
        user_input = display_response_command_and_prompt_user_input(response_command, config, ask_flag)  # prompt asking the user for confirmation before executing any command
        print()  # prints a new line before the result of the final command executed
        evaluate_input(user_input, response_command, shell, config, ask_flag)  # evaluate/execute the command
    except KeyboardInterrupt:
        # Ctrl+C (e.g. at the confirmation prompt): exit quietly instead of printing a traceback
        print()
        sys.exit(130)
    except EOFError:
        # Ctrl+D at a prompt: treat it as "no" and do nothing
        print()
        sys.exit(-1)


if __name__ == "__main__":
    main()
