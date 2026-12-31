"""Provider boundary for Sand Table.

The application consumes a small, provider-neutral streaming interface. This
module currently implements it with the OpenAI Responses API. Other providers
can implement the same interface without changing doctrine retrieval, map
search, exhibits, exports, or the staff workflow.
"""
import json
from types import SimpleNamespace
from contextlib import AbstractContextManager

from openai import OpenAI


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _tool_output(content):
    """Translate local tool results, including map previews, to Responses input."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return json.dumps(content, ensure_ascii=False, default=str)

    parts = []
    for item in content:
        kind = _get(item, "type")
        if kind == "text":
            parts.append({"type": "input_text", "text": _get(item, "text", "")})
        elif kind == "image":
            source = _get(item, "source", {})
            if _get(source, "type") == "base64":
                media_type = _get(source, "media_type", "image/jpeg")
                data = _get(source, "data", "")
                parts.append({
                    "type": "input_image",
                    "image_url": f"data:{media_type};base64,{data}",
                })
    return parts or json.dumps(content, ensure_ascii=False, default=str)


def _history_to_responses(messages):
    converted = []
    for message in messages:
        role = message.get("role")
        content = message.get("content", "")
        if isinstance(content, str):
            if content.strip():
                converted.append({"role": role, "content": content})
            continue
        if not isinstance(content, list):
            continue

        for block in content:
            kind = _get(block, "type")
            if kind == "text":
                value = _get(block, "text", "")
                if value:
                    converted.append({"role": role, "content": value})
            elif kind == "tool_use":
                converted.append({
                    "type": "function_call",
                    "call_id": _get(block, "id"),
                    "name": _get(block, "name"),
                    "arguments": json.dumps(_get(block, "input", {}), ensure_ascii=False),
                })
            elif kind == "tool_result":
                converted.append({
                    "type": "function_call_output",
                    "call_id": _get(block, "tool_use_id"),
                    "output": _tool_output(_get(block, "content", "")),
                })
    return converted


def _tools_to_responses(tools):
    converted = []
    for tool in tools:
        kind = tool.get("type")
        if kind == "web_search_20250305":
            # Preserve the repository's original blocked-domain policy.
            # The Responses API accepts blocked_domains in web_search filters.
            filters = {}
            blocked = tool.get("blocked_domains") or []
            if blocked:
                filters["blocked_domains"] = blocked
            search_tool = {"type": "web_search"}
            if filters:
                search_tool["filters"] = filters
            converted.append(search_tool)
        elif tool.get("name"):
            converted.append({
                "type": "function",
                "name": tool["name"],
                "description": tool.get("description", ""),
                "parameters": tool.get("input_schema", {"type": "object", "properties": {}}),
                "strict": False,
            })
    return converted


class _ResponseStream(AbstractContextManager):
    def __init__(self, client, model, max_tokens, system, tools, messages):
        self.client = client
        self.model = model
        self.max_tokens = max_tokens
        self.system = system
        self.tools = tools
        self.messages = messages
        self.current_message_snapshot = SimpleNamespace(content=[])
        self._response = None
        self._final = None

    def __enter__(self):
        instructions = self.system
        if isinstance(instructions, list):
            instructions = "\n\n".join(
                _get(item, "text", "") for item in instructions if _get(item, "type") == "text"
            )
        self._response = self.client.responses.create(
            model=self.model,
            instructions=instructions or None,
            input=_history_to_responses(self.messages),
            tools=_tools_to_responses(self.tools),
            max_output_tokens=self.max_tokens,
            stream=True,
            store=False,
        )
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        close = getattr(self._response, "close", None)
        if close:
            close()
        return False

    def __iter__(self):
        for event in self._response:
            event_type = _get(event, "type", "")
            if event_type == "response.output_text.delta":
                yield SimpleNamespace(
                    type="content_block_delta",
                    index=0,
                    delta=SimpleNamespace(type="text_delta", text=_get(event, "delta", "")),
                )
            elif event_type == "response.output_item.done":
                item = _get(event, "item")
                if _get(item, "type") == "web_search_call":
                    action = _get(item, "action", {})
                    query = _get(action, "query", "")
                    block = SimpleNamespace(
                        type="server_tool_use", name="web_search", input={"query": query}
                    )
                    self.current_message_snapshot.content.append(block)
                    yield SimpleNamespace(
                        type="content_block_stop",
                        index=len(self.current_message_snapshot.content) - 1,
                    )
            elif event_type in ("response.completed", "response.incomplete"):
                self._final = _get(event, "response")
            elif event_type == "response.failed":
                failed = _get(event, "response", {})
                error = _get(failed, "error", {}) or {}
                raise RuntimeError(
                    "OpenAI response failed: "
                    + str(_get(error, "message", "unspecified provider error"))
                )
            elif event_type == "error":
                error = _get(event, "error", {}) or {}
                raise RuntimeError(
                    "OpenAI streaming error: "
                    + str(_get(error, "message", "unspecified streaming error"))
                )

    def get_final_message(self):
        if self._final is None:
            raise RuntimeError("OpenAI Responses stream ended without a completed response.")

        blocks = []
        function_calls = []
        for item in _get(self._final, "output", []) or []:
            item_type = _get(item, "type")
            if item_type == "function_call":
                function_calls.append(item)
                try:
                    arguments = json.loads(_get(item, "arguments", "{}") or "{}")
                except (TypeError, ValueError):
                    arguments = {}
                blocks.append(SimpleNamespace(
                    type="tool_use",
                    id=_get(item, "call_id"),
                    name=_get(item, "name"),
                    input=arguments,
                ))
            elif item_type == "message":
                for part in _get(item, "content", []) or []:
                    if _get(part, "type") != "output_text":
                        continue
                    citations = []
                    for annotation in _get(part, "annotations", []) or []:
                        if _get(annotation, "type") == "url_citation":
                            citations.append(SimpleNamespace(
                                url=_get(annotation, "url"),
                                title=_get(annotation, "title"),
                                cited_text=None,
                            ))
                    text = _get(part, "text", "")
                    if text:
                        blocks.append(SimpleNamespace(
                            type="text", text=text, citations=citations
                        ))
            elif item_type == "web_search_call":
                # Retain a marker for diagnostics; actual source citations are
                # attached to output_text annotations above.
                action = _get(item, "action", {})
                blocks.append(SimpleNamespace(
                    type="web_search_tool_result",
                    content=SimpleNamespace(error_code=None, query=_get(action, "query", "")),
                ))

        status = _get(self._final, "status")
        if status == "failed":
            error = _get(self._final, "error", {}) or {}
            raise RuntimeError(
                "OpenAI response failed: "
                + str(_get(error, "message", "unspecified provider error"))
            )
        incomplete = _get(self._final, "incomplete_details", {}) or {}
        stop_reason = "tool_use" if function_calls else "end_turn"
        if status == "incomplete":
            if _get(incomplete, "reason") == "max_output_tokens":
                stop_reason = "max_tokens"
            else:
                raise RuntimeError(
                    "OpenAI response incomplete: "
                    + str(_get(incomplete, "reason", "unknown reason"))
                )
        elif status not in (None, "completed"):
            raise RuntimeError(f"Unexpected OpenAI response status: {status}")

        usage = _get(self._final, "usage", {})
        details = _get(usage, "input_tokens_details", {})

        return SimpleNamespace(
            content=blocks,
            usage=SimpleNamespace(
                input_tokens=_get(usage, "input_tokens", 0) or 0,
                output_tokens=_get(usage, "output_tokens", 0) or 0,
                cache_read_input_tokens=_get(details, "cached_tokens", 0) or 0,
            ),
            stop_reason=stop_reason,
        )


class _Responses:
    def __init__(self, client):
        self.client = client

    def stream(self, *, model, max_tokens, system, tools, messages):
        return _ResponseStream(self.client, model, max_tokens, system, tools, messages)


class SandTableProvider:
    """Normalized streaming provider interface used by app.py."""

    def __init__(self, api_key, model):
        if not api_key:
            raise RuntimeError(
                "OPENAI_API_KEY is not configured. Add it to Streamlit Community "
                "Cloud → App → Settings → Secrets."
            )
        self.model = model
        self._client = OpenAI(api_key=api_key)
        self.responses = _Responses(self._client)


def create_provider(provider_name, api_key, model):
    name = (provider_name or "openai").strip().lower()
    if name == "openai":
        return SandTableProvider(api_key=api_key, model=model)
    raise ValueError(
        f"Provider '{name}' is not implemented yet. The provider interface is "
        "ready for additional adapters; set AI_PROVIDER=openai for now."
    )
