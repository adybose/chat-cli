#!/usr/bin/env python3
# System and Core dependencies
import os
import platform
import re
import sys

# Read environment variables and config
import dotenv

# Read OS distro information
import distro

# OpenAI (openai>=1.0 client API)
import openai

# Formatting and colorization
from termcolor import colored


# Directory of this module (holds system_prompt.txt) and the project root (holds .env and config.yaml)
MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(os.path.dirname(MODULE_DIR))
SYSTEM_PROMPT_FILE = os.path.join(MODULE_DIR, "system_prompt.txt")
ENV_FILE = os.path.join(PROJECT_ROOT, ".env")
DEPRECATIONS_URL = "https://developers.openai.com/api/docs/deprecations"


# Placeholder values shipped in the example files, which are not API keys:
# openai_api_key in config.yaml.example and OPENAI_API_KEY in .env.example
PLACEHOLDER_API_KEYS = ("OPENAI_API_KEY(sk-...)", "<YOUR_OPENAI_API_KEY(example: sk-xxx)>")


def is_placeholder_api_key(key):
    """
    True for an empty key or a template value left in config.yaml/.env. Besides the shipped placeholders, this
    catches template markers that never occur in real keys (which only use letters, digits, '-' and '_'):
    <...>, (...), "...", whitespace, the bare variable name OPENAI_API_KEY, or sk-xxx.
    """
    if key is None:
        return True
    key = str(key).strip()
    return (not key
            or key in PLACEHOLDER_API_KEYS
            or any(marker in key for marker in ("<", ">", "(", ")", "..."))
            or any(char.isspace() for char in key)
            or key.upper() in ("OPENAI_API_KEY", "YOUR_OPENAI_API_KEY", "YOUR_API_KEY")
            or re.fullmatch(r"sk-x+", key, re.IGNORECASE) is not None)


# Set OpenAI API key
def set_api_key(config):
    """
    This method searches for the OpenAI API key from one of the available locations
    and stores it on the openai module, from where call_open_ai() passes it to the client.
    There are 2 options for the user to specify their OpenAI API key:
    - The OPENAI_API_KEY environment variable, or a ".env" file next to main.py with that line
    - Simply save the API key in the config.yaml configuration file
    """
    #1: Place a ".env" file in same directory as main.py with the line:
    #   OPENAI_API_KEY="<yourkey>"
    #   or do `export OPENAI_API_KEY=<yourkey>` before use
    #2. Simply add the key in the config.yaml file
    #   openai_api_key: <yourkey>
    # Placeholders copied from .env.example / config.yaml.example count as "not set" instead of being
    # sent to OpenAI (which would fail with a confusing 401 invalid_api_key error)
    dotenv.load_dotenv(ENV_FILE)
    candidates = (("OPENAI_API_KEY (environment or .env)", os.getenv("OPENAI_API_KEY")),
                  ("openai_api_key in config.yaml", (config or {}).get("openai_api_key")))

    openai.api_key = None
    ignored = []
    for source, key in candidates:
        if not is_placeholder_api_key(key):
            openai.api_key = str(key).strip()
            return
        if key is not None and str(key).strip():
            ignored.append(source)

    message = ("Failed: No OpenAI API key found. Set OPENAI_API_KEY in your environment or in "
               ".env, or set openai_api_key in config.yaml")
    if ignored:
        message += ". Ignored placeholder value of " + " and ".join(ignored)
    print(colored(message, 'red'))
    sys.exit(-1)


# Get Friendly Name of OS
def get_os_friendly_name():
    os_name = platform.system()

    if os_name == "Linux":
        return "Linux/" + distro.name(pretty=True)
    elif os_name == "Windows":
        return os_name
    elif os_name == "Darwin":
        return "Darwin/macOS"
    else:
        return os_name


# Load the system prompt (the rules) from system_prompt.txt
def get_system_prompt(shell):
    """
    Read the prompt template from system_prompt.txt next to this module and
    fill in the {shell} and {os} placeholders.
    """
    with open(SYSTEM_PROMPT_FILE, "r", encoding="utf-8") as prompt_file:
        system_prompt = prompt_file.read()
    system_prompt = system_prompt.replace("{shell}", shell)
    system_prompt = system_prompt.replace("{os}", get_os_friendly_name())
    return system_prompt.strip()


# Format the user's question
def format_question(text):
    """Strip the user's prompt and make it a question if it isn't one already."""
    text = text.strip()
    if not text.endswith(("?", ".")):
        text += "?"
    return text


# Upper limit of tokens for the generated reply
def get_max_completion_tokens(config):
    """
    Read the reply token limit from config.yaml's max_completion_tokens key, named after the
    Chat Completions API parameter (max_tokens is deprecated there in favour of max_completion_tokens).
    The max_tokens key of v0.1 config.yaml files is still honoured when max_completion_tokens is not set.
    Returns None when neither key is set, in which case the API default is used.
    """
    config = config or {}
    if config.get("max_completion_tokens") is not None:
        return config["max_completion_tokens"]
    return config.get("max_tokens")


# Point the user at the config.yaml setting behind an API error, if there is one
def get_config_hint(error, config):
    """
    Models get retired and not every model supports every parameter (e.g. reasoning models may only
    accept the default temperature), so when OpenAI rejects a setting, say which config.yaml key to change.
    """
    code = getattr(error, "code", None)
    param = getattr(error, "param", None)
    if code == "model_not_found" or param == "model":
        return (f"Check 'model' in config.yaml: '{(config or {}).get('model')}' is not available to your API key "
                f"(it may have been retired, see {DEPRECATIONS_URL}).")
    if param in ("temperature", "reasoning_effort", "max_completion_tokens"):
        return (f"Check '{param}' in config.yaml: the model '{(config or {}).get('model')}' does not accept this "
                f"value. Change it, or remove it to use the API default.")
    return None


# Call OpenAI using the OpenAI API key with the composed prompt
def call_open_ai(query, shell, config):
    # do we have a prompt from the user?
    if not query or not query.strip():
        print("No user prompt specified.")
        sys.exit(-1)

    # The rules from system_prompt.txt (with the shell and OS filled in) are the system prompt,
    # and the user's question is the user message
    system_prompt = get_system_prompt(shell)
    user_prompt = format_question(query)

    request = {
        "model": config["model"],
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
    }
    # temperature is optional: not every model supports it, e.g. reasoning models may only accept the default
    if config.get("temperature") is not None:
        request["temperature"] = config["temperature"]
    # reasoning_effort is optional: only reasoning models support it, and each model has its own default
    if config.get("reasoning_effort") is not None:
        request["reasoning_effort"] = config["reasoning_effort"]
    # max_completion_tokens is optional in the API; the deprecated max_tokens parameter is never sent
    max_completion_tokens = get_max_completion_tokens(config)
    if max_completion_tokens is not None:
        request["max_completion_tokens"] = max_completion_tokens

    # Call the Chat Completions API
    try:
        client = openai.OpenAI(api_key=openai.api_key)
        response = client.chat.completions.create(**request)
    except openai.OpenAIError as error:
        # Bad key, rate limit, network failure, ...: report it briefly instead of a traceback
        print(colored(f"Failed: OpenAI API error: {error}", 'red'))
        hint = get_config_hint(error, config)
        if hint:
            print(colored(hint, 'yellow'))
        sys.exit(-1)

    choice = response.choices[0]
    # The reply hit max_completion_tokens (which includes reasoning tokens): the command may be
    # missing or cut off mid-way, so it must not be offered for execution
    if choice.finish_reason == "length":
        limit = (f"the max_completion_tokens limit ({max_completion_tokens}). Increase max_completion_tokens "
                 f"in config.yaml" if max_completion_tokens is not None else "the model's output limit")
        print(colored(f"Failed: the reply was cut off at {limit}", 'red'))
        sys.exit(-1)

    # content can be None (e.g. a refusal or a filtered reply)
    content = choice.message.content
    return (content or "").strip()
