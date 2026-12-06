This is a repo for all AI-related config files for members we use at the guild.

To get started, you need to:
- get a token & account to access our AI infrastructure (ask Informationschefen)
- [install OpenCode](https://opencode.ai/) (preferably using your system's package manager if you're on Linux or macOS)
- [install the config files](#installation)
- for using the web UI (like ChatGPT), log into <https://chat.esek.se> with the account credentials you received from Informationschefen
- _optional: install the VSCode extension for OpenCode_

Log into <https://ai.esek.se/ui/> using `usage@esek.se` and `'YlS}j<N}QvIA'Z\1+5C` to see the usage of your account.

# AI tips

## What costs money?

> Everybody gets a quota of money / month. Therefore, reducing cost is the same as getting "more" out of the AI.

At the fundamental level, tokens cost money. Output tokens (what the AI writes (files, to you, asking to read files etc)) is often more expensive (~5x) than input tokens (what it reads). We have optimized the system prompt to limit how much it reads by searching instead of reading a whole file.

A single request to the AI API is made between each tool call (tool call: reading file, searching, web, writing file, running script). In every request, it sends the whole context (conversation / session) to the AI API. The conversation has been cached by the AI API but still costs a bit of money. With long contexts (>128K), most money is spent on these "cached tokens". For my codex usage, I had 3x more cost in cached tokens than input/output tokens. Therefore, it's important to create new sessions when you no longer need the context. Compacting the context is also a really useful tool. Models with shorter context is available to get auto-compaction sooner. Keeping the context short is also useful (which we try to achieve in the system prompt as mentioned above).

## Agent discovery

The biggest problem with LLMs is that they don't have the same intuition for the codebase that we have. To simulate that, it can be very useful to ask the agent to look through the project thoroughly and write it's findings about the structure and common patterns to the `AGENTS.md` file (`CLAUDE.md` if you're a sucker for Dario (not applicable for this repo (we want the ability of our agents to [shoot innocent children](https://en.wikipedia.org/wiki/Anthropic%E2%80%93United_States_Department_of_Defense_dispute#Dispute) /j))). A command (`/analyze`) is available with this opencode config which does precisely this.

If you're starting work in a project without that information in the `AGENTS.md` file, I'd suggest running that command. Running it periodically could be good also.

What this basically does it feed the context when it starts with some very useful information about the project, which makes it have something similar to that intuition we humans have.

## Prompt "engineering"

Look in the system prompt of the `esek.md` file for inspiration, but we try to keep all the "prompt engineering" in that so we don't have to retype it each session:)

In general though, it's very useful to create a plan with the AI (just write a markdown document and ask it to ask questions about the implementation specifics) before letting it go on on it's own.

## Reasoning effort / thinking

You can change the reasoning effort of the model. That just changes how much it thinks before giving an answer. Try increasing it before selecting a bigger model (it's still way cheaper!).

## Web search

The agent can search the web through Exa. The hosted `search` MCP server forwards
your existing OpenCode token to the AI gateway, so you do not need an Exa key and
search costs are billed through the gateway. OpenCode's built-in web search tool
is disabled, so all searches go through the gateway. Ask for current information;
if the agent does not search by itself, name the tool: "use the search tool to find ...".

# Installation

To install the opencode configuration files from this repository:

```bash
python3 install_opencode_config.py
```

This will copy the files to your user's opencode config directory and prompt for your API key, which will be written to the config file.

## Manual Installation

### Linux/macOS

```bash
# Copy the files to your opencode config directory
CONFIG_DIR="$(opencode debug paths config)"
mkdir -p "$CONFIG_DIR/agents" "$CONFIG_DIR/commands"
cp opencode-template.jsonc "$CONFIG_DIR/opencode.jsonc"
cp agents/esek.md "$CONFIG_DIR/agents/"
cp commands/analyze.md "$CONFIG_DIR/commands/"
```

#### NixOS

This repository has a nix flake which exposes all files.

```nix
inputs.esek-ai.url = "github:esek/ai";
```

Home-manager example using flake-parts
```nix
  flake.homeModules.opencode =
    {
      pkgs,
      lib,
      inputs,
      ...
    }:
    let
      ai-source = inputs.esek-ai.source;
    in
    {
      programs.opencode = {
        enable = true;
        settings = builtins.fromJSON ( builtins.replaceStrings ["<token goes here>"] [(builtins.replaceStrings ["\n"] [""] (builtins.readFile /secrets/esek/opencode.key))] (builtins.readFile (ai-source + "/opencode-template.jsonc")) );
        agents = ai-source + "/agents";
        commands = ai-source + "/commands";
      };
    };
```

### Windows (PowerShell)

```powershell
# Copy the files to your opencode config directory
$ConfigDir = opencode debug paths config
New-Item -ItemType Directory -Force -Path "$ConfigDir\agents", "$ConfigDir\commands"
Copy-Item opencode-template.jsonc "$ConfigDir\opencode.jsonc"
Copy-Item agents\esek.md "$ConfigDir\agents\"
Copy-Item commands\analyze.md "$ConfigDir\commands\"
```

# API Key Setup

The API key is automatically configured during installation. If you need to update it later, simply run the install script again:

```bash
python3 install_opencode_config.py
```

It will prompt you for your API key and update the configuration file.

If you install manually, replace both `<token goes here>` placeholders (provider and search MCP) with the same key.

## Updating

After installation:
- Edit files in this repository:
  - `opencode-template.jsonc`
  - `agents/esek.md`
  - `commands/analyze.md`
- Run the install script again to copy the updated files:
  ```bash
  python3 install_opencode_config.py
  ```

# Hosting

The Exa search tool lives behind LiteLLM, so clients never receive an Exa key.
Set `EXA_API_KEY` in `hosting/.env`, then start the gateway and the MCP bridge:

```bash
docker compose -f hosting/compose.yaml up -d litellm search-mcp
```

`mcp/litellm_search_mcp.py` is a dependency-free MCP bridge. It accepts the
caller's LiteLLM key and calls `http://litellm:4000/v1/search/exa-search`;
Traefik exposes it at <https://ai.esek.se/mcp>.

## Testing web search

The commands below use `$OPENCODE_API_KEY`. The installer saves it in
`~/.config/opencode/.env`; load it with `set -a; source ~/.config/opencode/.env; set +a`,
or paste your key directly.

Test the gateway's Exa tool directly:

```bash
curl -sS https://ai.esek.se/v1/search/exa-search \
  -H "Authorization: Bearer $OPENCODE_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"query": "latest Bun release", "max_results": 3}'
```

Test the hosted MCP endpoint (a real key is required):

```bash
curl -sS https://ai.esek.se/mcp \
  -H "Authorization: Bearer $OPENCODE_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-11-25","capabilities":{},"clientInfo":{"name":"curl","version":"1"}}}'

curl -sS https://ai.esek.se/mcp \
  -H "Authorization: Bearer $OPENCODE_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'

curl -sS https://ai.esek.se/mcp \
  -H "Authorization: Bearer $OPENCODE_API_KEY" \
  -H "Content-Type: application/json" \
  -H "Accept: application/json, text/event-stream" \
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"web","arguments":{"query":"latest Bun release","max_results":3}}}'
```

Finally run `opencode mcp list`; it should report `✓ search connected`. Then ask
OpenCode to use the search tool.
