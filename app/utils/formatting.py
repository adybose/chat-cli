#!/usr/bin/env python3

# System and Core dependencies
import os
import subprocess
import sys

# Formatting and colorization
from termcolor import colored

# Copy-Paste clipboard functionality
import pyperclip

from app.utils.openai import call_open_ai


# Lowercase starts of replies where the model refused or could not answer instead of returning a command
REFUSAL_PREFIXES = ("sorry", "i'm", "i\u2019m", "i am")


def check_for_issue(response):
    """
      Check for issues with executing the request
      Exits if the response is empty or is a refusal/apology instead of a command (case-insensitive)
    """
    if not response or not response.strip():
        print(colored("Failed: the model returned an empty response. "
                      "If you are using a reasoning model, try raising max_completion_tokens in config.yaml.", 'red'))
        sys.exit(-1)
    if response.strip().lower().startswith(REFUSAL_PREFIXES):
        print(colored("Failed: " + response, 'red'))
        sys.exit(-1)


def check_for_markdown(response):
    """
      Handle issue when response returned is in Markdown format
      Odd corner case, sometimes ChatCompletion returns markdown
    """
    if "```" in response:
        print(colored("The proposed command contains markdown, hence did not execute the response directly: \n", 'red') + response)
        sys.exit(-1)


def missing_posix_display():
    """
      Check if POSIX display exists
    """
    display = subprocess.check_output("echo $DISPLAY", shell=True)
    return display == b'\n'


def clipboard_unavailable():
    """
      The clipboard needs a display on Linux/BSD; Windows and macOS (pbcopy) don't need $DISPLAY
    """
    return os.name == "posix" and sys.platform != "darwin" and missing_posix_display()


def evaluate_input(user_input, command, shell, config, ask_flag=False):
    """
      Evaluate the user_input after the command response is displayed.
      Based on the user_input from the displayed options, executes (Y/Enter), modifies
      the prompt (M) or copies the command to the clipboard (C); anything else does nothing
    """
    if user_input.upper() == "Y" or user_input == "":
        if shell == "powershell.exe":
            subprocess.run([shell, "/c", command], shell=False)
        else:  # Unix: /bin/bash /bin/zsh: uses -c both Ubuntu and macOS should work, others might not
            subprocess.run([shell, "-c", command], shell=False)

    if user_input.upper() == "M":
        print("Modify prompt (just type your prompt without alias or ask flag): ", end = '')  # modify the prompt and not the response command
        modded_query = input()
        modded_response = call_open_ai(modded_query, shell, config)
        check_for_issue(modded_response)  # should check if the response command is valid and doesn't produce errors
        check_for_markdown(modded_response)
        modded_user_input = display_response_command_and_prompt_user_input(modded_response, config, ask_flag)  # response_command, config, ask_flag
        print()
        evaluate_input(modded_user_input, modded_response, shell, config, ask_flag)

    if user_input.upper() == "C":
        if clipboard_unavailable():
            return
        try:
            pyperclip.copy(command)
        except pyperclip.PyperclipException:
            print(colored("Failed: could not find a clipboard mechanism (on Linux install xclip, xsel "
                          "or wl-clipboard). Command was not copied.", 'red'))
            return
        print(f"Copied Command {command} to clipboard")


def display_response_command_and_prompt_user_input(response, config=None, ask_flag=False):
    """
      Display generated shell command/script from the user's input prompt
      Does not execute the command, but optionally displays a prompt
      Asking the user for confirmation before executing any command
      Returns user_input (Y, N, C or M), or "Y" when safety is off and no ask flag is given
    """
    config = config or {}
    print("Command: " + colored(response, 'blue'))

    # Safety is only off when explicitly disabled (false/0); an empty value keeps it on
    if config.get("safety") == False and not ask_flag:
        return "Y"

    prompt_text = "Execute command? [Y]es [n]o [c]opy to clipboard [m]odify ==> "
    if clipboard_unavailable():
        prompt_text = "Execute command? [Y]es [n]o [m]odify ==> "
    print(prompt_text, end='')
    user_input = input()
    return user_input
