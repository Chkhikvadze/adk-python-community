# Copyright (c) 2026 Desearch
# SPDX-License-Identifier: MIT

"""Build an ADK-native, search-only connection to Desearch MCP."""

import os

from google.adk.tools.mcp_tool.mcp_session_manager import StreamableHTTPConnectionParams
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset


def desearch_toolset() -> McpToolset:
  """Create a web-search toolset with a runtime-only Desearch credential.

  Set DESEARCH_API_KEY in the process environment before calling. The key is
  sent as an x-api-key header to the fixed HTTPS MCP endpoint. It is never a
  model-visible tool argument. The server supplies the tool schema, title,
  readOnlyHint annotation and results; this adapter duplicates no API logic.

  Each instance belongs to one credential and agent lifecycle. Close it with
  ``await toolset.close()`` when finished. Recreate it after rotating the key.

  Returns:
    An ADK McpToolset exposing only the server's web-search tool.

  Raises:
    ValueError: If the key is missing or is not a printable ASCII header token.
  """
  api_key = os.environ.get("DESEARCH_API_KEY", "")
  if not api_key or any(not "!" <= character <= "~" for character in api_key):
    raise ValueError(
        "Set DESEARCH_API_KEY to a non-empty printable ASCII key without"
        " spaces."
    )
  return McpToolset(
      connection_params=StreamableHTTPConnectionParams(
          url="https://mcp.desearch.ai/mcp",
          headers={"x-api-key": api_key},
          timeout=30,
          sse_read_timeout=120,
      ),
      tool_filter=["web-search"],
  )
