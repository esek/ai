# My learnings

- OpenCode's shared client configuration is `opencode-template.jsonc`; the installer generates the user's global config. Gateway deployments and model aliases live in `hosting/litellm_config.yaml`.
- Claude models behind the shared OpenAI-compatible provider need model-level `compatibility.cacheFormat: "anthropic"` for OpenCode V2 to emit prompt-cache breakpoints, including selectable aliases.
- Alternatively, OpenRouter Claude deployments can enable automatic caching centrally via `litellm_params.extra_body.cache_control`; deployment settings also apply to router aliases, without client-side breakpoints.
- Exa web search is a LiteLLM `search_tools` entry (`search_provider: exa_ai`, key `EXA_API_KEY`), so clients never hold the Exa key.
- `mcp/litellm_search_mcp.py` is a dependency-free MCP bridge. It runs over stdio or `--http`; the `search-mcp` compose service hosts it at `https://ai.esek.se/mcp` and forwards the caller's LiteLLM key to `http://litellm:4000/v1/search/exa-search`.
- OpenCode uses that bridge as the remote MCP server `search` with `oauth: false` and `protocol: "legacy"`; its tool is `search_web` (`tools.search.web` in Code Mode). The built-in `websearch` tool is disabled so gateway search is the only path.
- LiteLLM's `websearch_interception` does not recognize OpenCode's built-in `websearch` tool name, so it cannot replace the MCP bridge.

## OpenRouter Integration

Current gateway models in `hosting/litellm_config.yaml`:

- **deepseek-v4.1-flash** (global endpoint) → `openrouter/deepseek/deepseek-v4.1-flash-1017:floor`
- **gpt-6-luna** (EU endpoint) → `openrouter/openai/gpt-6-luna`
- **claude-haiku-5.5** (EU endpoint) → `openrouter/anthropic/claude-haiku-5.5`
- **gpt-6.1-terra** (EU endpoint) → `openrouter/openai/gpt-6.1-terra`

### Configuration Details
- OpenRouter models use `OPENROUTER_API_KEY`; Exa also needs `EXA_API_KEY`.
- EU endpoints use `https://eu.openrouter.ai/api/v1` (via `OR_EU_API_BASE` env var)
- Global OpenRouter endpoint uses `https://openrouter.ai/api/v1` (via `OR_GLOBAL_API_BASE` env var)
- Real model names are aliased via `router_settings.model_group_alias` in `litellm_config.yaml`
- OpenRouter provider routing uses `extra_body.provider.order` in `litellm_params` (NOT `provider` directly)
- Aliases available in opencode: `external-cheap`, `eu-cheap`, `eu-medium`, `eu-expensive`

- `install_opencode_config.py` locates the global config via `opencode debug paths config` (V2; V1's `opencode config-dir` is gone) and falls back to `$XDG_CONFIG_HOME/opencode` / `~/.config/opencode` on all platforms including macOS, creating the directory if missing. Avoid writing to system dirs (`/etc/opencode`, `/Library/Application Support/opencode`) in the user installer.
