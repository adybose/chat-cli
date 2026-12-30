# Simple installer for chat-cli in the user's home directory.
# Run it from the repo root with `source setup.sh` (bash or zsh).

# Add an alias to a login script, or update the one a previous setup created
_chatcli_add_alias() {
  local name="$1" value="$2" rc_file="$3"
  local line="alias $name=\"$value\""
  local current=""
  [ -f "$rc_file" ] && current=$(grep "^alias $name=" "$rc_file")

  if [ -z "$current" ]; then
    # Don't glue the alias to a last line that has no newline
    [ -s "$rc_file" ] && [ -n "$(tail -c 1 "$rc_file")" ] && echo >> "$rc_file"
    echo "$line" >> "$rc_file"
  elif [ "$current" = "$line" ]; then
    echo "alias $name already created"
  elif echo "$current" | grep -q "chat-cli/main.py"; then
    # Write back into the same file, so that a symlinked login script stays a symlink
    local updated
    updated=$(grep -v "^alias $name=.*chat-cli/main\.py" "$rc_file"; echo "$line")
    printf '%s\n' "$updated" > "$rc_file"
    echo "alias $name updated"
  else
    echo "Note: $rc_file already has a different alias $name, leaving it unchanged."
  fi
}

_chatcli_setup() {
  if [ ! -f main.py ] || [ ! -d app ]; then
    echo "Failed: run this script from the root of the chat-cli repository."
    return 1
  fi

  echo "Hello Terminal >_"
  echo "Running chat-cli setup.sh ..."
  echo
  echo "- Creating chat-cli/ in home directory..."
  local target_dir="$HOME/chat-cli"
  local target_main="$target_dir/main.py"
  mkdir -p "$target_dir" || return 1

  echo "- Copying files..."
  # Replace app/ completely, so that files removed from the repo don't linger
  rm -rf "$target_dir/app"
  cp -R main.py app "$target_dir" || return 1
  if [ -f config.yaml ]; then
    cp config.yaml "$target_dir" || return 1
  elif [ ! -f "$target_dir/config.yaml" ]; then
    echo "- No config.yaml found, using config.yaml.example..."
    cp config.yaml.example "$target_dir/config.yaml" || return 1
  fi
  if [ -f .env ]; then
    echo "- Copying .env (API key)..."
    cp .env "$target_dir"
    chmod 600 "$target_dir/.env"
  fi
  chmod +x "$target_main"

  # Run with the Python that has the dependencies, whether or not its virtual environment is active
  local python_bin="$PWD/chatclienv/bin/python"
  [ -x "$python_bin" ] || python_bin=$(command -v python3)
  local command_line="'$python_bin' '$target_main'"

  # Creates two aliases for use
  echo "- Creating aliases chat and clio..."
  alias chat="$command_line"
  alias clio="$command_line"

  # Add the aliases to the logon scripts
  # Depends on your shell
  local rc_file=""
  case "${SHELL##*/}" in
    bash) rc_file="$HOME/.bash_aliases" ;;
    zsh)  rc_file="$HOME/.zshrc" ;;
  esac
  if [ -n "$rc_file" ]; then
    echo "- Adding aliases to $rc_file"
    _chatcli_add_alias chat "$command_line" "$rc_file"
    _chatcli_add_alias clio "$command_line" "$rc_file"
  else
    echo "Note: Shell was not bash or zsh."
    echo "      Consider configuring aliases (like chat and/or clio) manually by adding them to your login script, e.g:"
    echo "      alias chat=\"$command_line\""
  fi

  local version
  version=$(sed -n 's/^__version__ = "\(.*\)"$/\1/p' app/__init__.py)
  echo
  echo "Setup Complete! Successfully installed chat-cli v$version"
  echo "Run this script when there is a new update. Follow https://github.com/adybose/chat-cli"
  echo
  echo "Make sure you have the OpenAI API key set via one of these options:"
  echo "  - the OPENAI_API_KEY environment variable"
  echo "  - $target_dir/.env"
  echo "  - $target_dir/config.yaml"
  echo
  echo "May the Force be with You!"
}

_chatcli_setup
