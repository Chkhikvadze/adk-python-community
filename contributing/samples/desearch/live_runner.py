# Copyright (c) 2026 Desearch
# SPDX-License-Identifier: MIT

"""Reproducible live ADK Runner smoke; prints only parsed public sources.

The scripted BaseLlm selects a tool deterministically, without an LLM API key.
ADK Runner, tool discovery, MCP transport and Desearch responses are real.
"""

import asyncio
import json
import logging
import os
from urllib.parse import urlsplit

from google.adk.agents import LlmAgent
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.adk.runners import InMemoryRunner
from google.genai import types

from google.adk_community.tools.desearch import desearch_toolset


class SearchModel(BaseLlm):
  """Choose the tool once; leave actual execution to ADK."""

  model: str = "deterministic-search-smoke"
  query: str

  async def generate_content_async(self, llm_request, stream=False):
    last = llm_request.contents[-1]
    if any(part.function_response for part in last.parts or []):
      part = types.Part(text="Search complete.")
    else:
      assert set(llm_request.tools_dict) == {"web-search"}
      tool = llm_request.tools_dict["web-search"]
      annotations = tool.raw_mcp_tool.annotations.model_dump(by_alias=True)
      assert annotations.get("title")
      assert annotations.get("readOnlyHint") is True
      assert os.environ["DESEARCH_API_KEY"] not in (
          tool._get_declaration().model_dump_json()
      )
      part = types.Part(
          function_call=types.FunctionCall(
              name="web-search", args={"query": self.query}
          )
      )
    yield LlmResponse(content=types.Content(role="model", parts=[part]))


def sources(value):
  """Read JSON MCP content and keep only useful title/HTTPS source pairs."""
  found = []
  if isinstance(value, str):
    try:
      return sources(json.loads(value))
    except (ValueError, TypeError):
      return []
  if isinstance(value, dict):
    title = value.get("title") or value.get("name")
    url = value.get("url") or value.get("link")
    if isinstance(title, str) and title.strip() and isinstance(url, str):
      parsed = urlsplit(url)
      if parsed.scheme == "https" and parsed.hostname:
        found.append({"title": title, "url": url})
    for child in value.values():
      found.extend(sources(child))
  elif isinstance(value, list):
    for child in value:
      found.extend(sources(child))
  return found


async def run_query(query):
  toolset = desearch_toolset()
  agent = LlmAgent(
      name="desearch_smoke",
      model=SearchModel(query=query),
      tools=[toolset],
  )
  runner = InMemoryRunner(agent=agent, app_name="desearch_smoke")
  try:
    session = await runner.session_service.create_session(
        app_name="desearch_smoke", user_id="smoke"
    )
    responses = []
    async for event in runner.run_async(
        user_id="smoke",
        session_id=session.id,
        new_message=types.Content(role="user", parts=[types.Part(text=query)]),
    ):
      for part in event.content.parts if event.content else []:
        if part.function_response:
          assert part.function_response.name == "web-search"
          responses.append(part.function_response.response)
    assert responses, "Runner produced no function response"
    return responses
  finally:
    await runner.close()


def is_auth_rejection(error):
  """Classify status codes without formatting exception messages/headers."""
  response = getattr(error, "response", None)
  if getattr(response, "status_code", None) in (401, 403):
    return True
  children = list(getattr(error, "exceptions", []))
  children.extend(
      child for child in (error.__cause__, error.__context__) if child
  )
  return any(is_auth_rejection(child) for child in children)


async def main():
  # Dependencies can log transport diagnostics. Keep smoke output explicit.
  logging.disable(logging.CRITICAL)
  original_key = os.environ.get("DESEARCH_API_KEY")
  assert original_key, "Inject DESEARCH_API_KEY through the secret runner"
  for query in (
      "Google Agent Development Kit Python documentation",
      "Python asyncio official documentation",
  ):
    response = await run_query(query)
    parsed = sources(response)
    assert parsed, "Search returned no useful title/HTTPS source pairs"
    assert original_key not in json.dumps(response), "Credential in response"
    print(
        json.dumps({
            "query": query,
            "sources": parsed[:3],
            "annotations": "title and readOnlyHint verified",
            "schema": "credential absent",
        })
    )

  del os.environ["DESEARCH_API_KEY"]
  try:
    await run_query("must not execute without a credential")
  except ValueError:
    print(json.dumps({"omitted_key": "rejected locally before network"}))
  else:
    raise AssertionError("Missing key was accepted")
  os.environ["DESEARCH_API_KEY"] = "invalid-adk-smoke-key"
  try:
    response = await run_query("must reject an invalid credential")
  except Exception as error:
    if not is_auth_rejection(error):
      raise AssertionError(
          "Invalid-key check failed without auth status"
      ) from None
    print(json.dumps({"invalid_key": "remote HTTP 401/403 rejection"}))
  else:
    # Some MCP hosts reject inside the tool response instead of HTTP transport.
    assert not sources(response), "Invalid key returned search sources"
    serialized = json.dumps(response).lower()
    assert any(
        marker in serialized
        for marker in (
            "unauthorized",
            "invalid api key",
            "authentication",
            "http 401",
            "http 403",
        )
    ), "Invalid key was not explicitly rejected"
    assert any(item.get("isError") is True for item in response)
    print(json.dumps({"invalid_key": "remote MCP authentication rejection"}))
  finally:
    os.environ["DESEARCH_API_KEY"] = original_key


if __name__ == "__main__":
  try:
    asyncio.run(main())
  except Exception as error:
    # No raw exception text: third-party errors may contain request metadata.
    print(json.dumps({"smoke": "failed", "error_type": type(error).__name__}))
    raise SystemExit(1) from None
