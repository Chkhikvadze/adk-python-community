# Desearch web search for Google ADK

Connect an ADK agent to the [Desearch MCP server](https://github.com/Desearch-ai/mcp-desearch)
using ADK's native `McpToolset` and Streamable HTTP. This adapter exposes only
`web-search`; the server supplies the schema, results and annotations.

## Install and use

This contribution is not released. From its repository checkout, with Python
3.11 or newer:

```sh
uv venv --python 3.11
uv pip install --python .venv/bin/python . 'google-adk[mcp]==2.14.1' 'mcp==2.3.0'
```

Inject `DESEARCH_API_KEY` into the process environment through your secret
manager, then construct an agent with your configured ADK model:

```python
from google.adk.agents import LlmAgent
from google.adk_community.tools.desearch import desearch_toolset

tools = desearch_toolset()
agent = LlmAgent(
    name="research_assistant",
    model="YOUR_CONFIGURED_ADK_MODEL",
    instruction="Search the web when needed and cite source URLs.",
    tools=[tools],
)
```

Run the agent using your ADK Runner. Close the Runner with
`await runner.close()`; if using the toolset directly, close it in a `finally`
block with `await tools.close()`. Recreate a toolset after rotating its key.
Model-provider credentials are configured separately.

The endpoint is fixed to `https://mcp.desearch.ai/mcp`. The key travels in an
`x-api-key` header and is never a model-visible tool argument. Missing, empty,
non-ASCII, whitespace or control-containing keys fail locally. Invalid keys
are rejected remotely; applications must check MCP error responses rather
than treating them as search results. Do not log connection objects or headers.
Queries and results pass through your ADK session and model.

The remote schema accepts a `query` and an optional non-negative `start`
pagination offset. Other MCP tools are excluded by the adapter's filter.

## Verify

The reproducible smoke uses a deterministic `BaseLlm` with an actual
`InMemoryRunner`. Tool discovery, MCP transport and remote searches are real;
hosted-model tool selection and ADK Web are not tested. No model API key is
needed. Tested dependency versions are Python 3.11, ADK 2.14.1 and MCP 2.3.0.

```sh
uv pip install --python .venv/bin/python '.[test]' isort pyink
.venv/bin/python -m pytest -q tests/unittests/tools/desearch
.venv/bin/isort --check-only src/google/adk_community/tools/desearch tests/unittests/tools/desearch contributing/samples/desearch
.venv/bin/pyink --target-version py311 --check src/google/adk_community/tools/desearch tests/unittests/tools/desearch contributing/samples/desearch
uv build
uv venv --python 3.11 .wheel-venv
uv pip install --python .wheel-venv/bin/python dist/*.whl 'google-adk[mcp]==2.14.1' 'mcp==2.3.0'
# With DESEARCH_API_KEY injected by your secret manager:
.wheel-venv/bin/python contributing/samples/desearch/live_runner.py
```

The smoke verifies two queries with titled HTTPS sources, read-only annotations,
credential-free schemas, missing-key rejection and invalid-key rejection. It
prints bounded public results and no raw exception text. Unit tests are isolated
from network access. The adapter and its accompanying test and smoke source are
provided under the [MIT license](LICENSE).

Product: https://desearch.ai · Documentation: https://docs.desearch.ai
