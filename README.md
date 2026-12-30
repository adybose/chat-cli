# chat-cli
AI Superpowers in your Terminal `>_`


# License
[MIT](LICENSE)


> **DISCLAIMER!!** This software is currently in an early alpha stage. Use with Caution ⚠️
>
> The application needs your OpenAI API key to generate response. More models coming soon.
>
> We welcome you to take it for a spin, but we do not guarantee the application running fully as per the usage guidelines.


# Usage
## Basic Usage
There are two base commands available for using the application: 
`chat`, and `clio`.

Just type `chat` or `clio` to see the detailed usage information like shown below:
```

chat-cli v0.2.0
AI Superpowers in your Terminal >_

Usage: [ALIAS] [OPTION] [PROMPT]

Aliases:
  chat              The default alias available universally out of the box.
                    Expert in executing tasks in *nix Operating Systems
  clio              The default Agent alias available universally out of the box.
                    Expert in executing tasks in *nix Operating Systems

Options:
  -a, --ask         Ask the user for confirmation before executing any command.
                    Used only after the alias name and before PROMPT along with Safety config set to 'Off'
  -h, --help        Show this usage information.
  -v, --version     Show the installed version.

* Model        : gpt-6.2-sol
* Effort       : medium
* Temperature  : API default
* Max. Tokens  : 4000
* Safety       : On

```
> **Note:** The command `clio` is an acronym for **Command Line Input Output**, coined to provide a friendly alias to invoke this general-purpose CLI application. You can create your own aliases to invoke the application.

This is the default Inline Mode available out of the box. Check out some of the usage examples below:
```bash
clio what is the time now in Paris

clio show me some funny unicode characters

clio show me the top three processes consuming the most CPU
```

To check which version is installed (this needs no API key):
```bash
chat --version
```

## More Usage (Coming Soon)
- Create your own specialized agents whom you can invoke in Inline Mode using their individual aliases
 - Open **chat-cli** in Shell mode to interact with the application in a conversational interface to execute more complex tasks.

    Just type `chat` from your terminal to start **chat-cli** in an interactive Shell Mode like so:
    ```
    chat-cli v0.2.0 | Using Model: gpt-6.2-sol | Using Agent: clio | Just Enter your query and Press Enter to get the response. Press Esc for Help, Ctrl+C to Exit
    ```


# Local Development Setup

## Initial Setup (Step 1/2)
To begin the setup for the application, first you need to download the project repository from Github:
- Download the repository:
  ```bash
  git clone https://github.com/adybose/chat-cli.git
  ```
- `cd` into the repository root:
  ```bash
  cd chat-cli
  ```
- From the repo root, create a python virtual environment and activate it:
  ```bash
  python3 -m venv chatclienv
  source chatclienv/bin/activate
  ```
- Install the latest dependencies from the requirements.txt file:
  ```bash
  pip3 install -r requirements.txt
  ```

- Create a **config.yaml** configuration file from **config.yaml.example** template file. You can specify which OpenAI model you want to query (`gpt-6.2-sol` by default), its `reasoning_effort`, and other settings in this file. The safety switch can also be found in this configuration file.
- Create a **.env** file from the **.env.example** file to store environment variables that you want for this application.


> ### Important: OpenAI API Key Configuration
>
> If you have an OpenAI API Key with usage credits, you can configure it for your project on Linux and macOS using either of the two methods mentioned below (the first one takes precedence):
> - You can either `export OPENAI_API_KEY=<yourkey>`, or have a `.env` file in the same directory as `main.py` with `OPENAI_API_KEY="<yourkey>"` as a line
> - Add the key to the `config.yaml` configuration file


## Further Setup (Step 2/2)
After fetching the repository and setting up a Python environment with all the dependencies installed, complete the setup of the application using one of the below ways:

### 1. Setup on Linux and MacOS using the Setup script `setup.sh`
After downloading and initial setup as mentioned above, simply run the command `source setup.sh`. This does the following things:
- Copies the necessary files to `~/chat-cli/`
- Creates two aliases `chat` and `clio` that run `~/chat-cli/main.py` with the Python from the repo's `chatclienv` virtual environment (or `python3` if there is none), so you don't need to activate it. Keep the repo folder in place, since the aliases use it
- Adds the aliases to the `~/.bash_aliases` or `~/.zshrc` file, and updates them if an earlier setup added them

Run it again after pulling an update or changing your settings: it replaces the installed code, and also the installed `config.yaml` and `.env` if the repo has its own.

Now (after configuring your OpenAI API key for your application as explained), you can start running the program from the command line like so:
```bash
clio what is the time now in Paris
```

### 2. Manually Configuring On Linux and MacOS
If you want to manually complete the setup after completing the Initial Setup without using the `setup.sh` script, follow the steps below:
- From the repo root, create an alias to invoke `main.py` with the Python of the virtual environment:
  ```
  alias chat="$(pwd)/chatclienv/bin/python $(pwd)/main.py"
  alias clio="$(pwd)/chatclienv/bin/python $(pwd)/main.py" #optional
  ```
- Now (after configuring your OpenAI API key for your application as explained), you can call the program using the alias followed by your natural language query from the shell like below:
  ```
  clio what is the time now in Paris
  ```


> ### CAUTION!! Disabling the Safety Switch
>
> By default `clio` will prompt the user before executing commands. 
>
> To have clio run commands right away when they come back from OpenAI, change the `safety` setting in the `config.yaml` to `false`.

If you still want to inspect the command that is executed when safety is off, add the `-a` argument, Example:
```bash
clio -a delete the file test.txt
```

That's all you need to start using **chat-cli** on your local Linux or macOS machine.

## Running the Tests
The tests need no API key and make no requests to OpenAI:
```bash
pip3 install pytest
python3 -m pytest -q
```

May the _force_ be with you ⚡

---
#### ©️ 2023 [chat-cli](https://github.com/adybose/chat-cli/) | Made with  ❤️  in  🇮🇳
