# Copyright (c) 2026 Desearch
# SPDX-License-Identifier: MIT

"""Isolated adapter tests; no credentials or remote requests required."""

from unittest.mock import AsyncMock

from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
from mcp.types import ListToolsResult
from mcp.types import Tool
from mcp.types import ToolAnnotations
import pytest

from google.adk_community.tools.desearch import desearch_toolset


@pytest.mark.parametrize(
    "key",
    [None, "", " ", "\t", "key\n", "a b", "a\rb", "a\x01b", "a\x7fb", "clé"],
)
def test_missing_or_unsafe_key_rejected(monkeypatch, key):
  if key is None:
    monkeypatch.delenv("DESEARCH_API_KEY", raising=False)
  else:
    monkeypatch.setenv("DESEARCH_API_KEY", key)
  with pytest.raises(ValueError, match="Set DESEARCH_API_KEY") as error:
    desearch_toolset()
  assert str(error.value) == (
      "Set DESEARCH_API_KEY to a non-empty printable ASCII key without spaces."
  )


def test_fixed_endpoint_and_runtime_header(monkeypatch):
  monkeypatch.setenv("DESEARCH_API_KEY", "test-only-sentinel")
  toolset = desearch_toolset()
  assert isinstance(toolset, McpToolset)
  params = toolset._connection_params
  assert params.url == "https://mcp.desearch.ai/mcp"
  assert params.headers == {"x-api-key": "test-only-sentinel"}
  assert params.timeout == 30
  assert params.sse_read_timeout == 120


async def test_native_filter_schema_and_annotations(monkeypatch):
  monkeypatch.setenv("DESEARCH_API_KEY", "test-only-sentinel")
  toolset = desearch_toolset()
  schema = {
      "type": "object",
      "properties": {"query": {"type": "string"}},
      "required": ["query"],
  }
  remote_tools = ListToolsResult(
      tools=[
          Tool(
              name="web-search",
              description="Search public web sources.",
              inputSchema=schema,
              annotations=ToolAnnotations(
                  title="Web Search", readOnlyHint=True
              ),
          ),
          Tool(name="people-search", inputSchema={"type": "object"}),
      ]
  )
  monkeypatch.setattr(
      toolset, "_execute_with_session", AsyncMock(return_value=remote_tools)
  )
  tools = await toolset.get_tools()
  assert [tool.name for tool in tools] == ["web-search"]
  declaration = tools[0]._get_declaration().model_dump_json()
  assert "query" in declaration
  assert "test-only-sentinel" not in declaration
  assert "DESEARCH_API_KEY" not in declaration
  annotations = tools[0].raw_mcp_tool.annotations.model_dump(by_alias=True)
  assert annotations["title"] == "Web Search"
  assert annotations["readOnlyHint"] is True
  await toolset.close()


def test_new_instance_reads_rotated_key(monkeypatch):
  monkeypatch.setenv("DESEARCH_API_KEY", "test-first")
  first = desearch_toolset()
  monkeypatch.setenv("DESEARCH_API_KEY", "test-second")
  second = desearch_toolset()
  assert first._connection_params.headers == {"x-api-key": "test-first"}
  assert second._connection_params.headers == {"x-api-key": "test-second"}
