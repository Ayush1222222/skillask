"""Parse `claude -p --output-format stream-json` output."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Stream:
    init: dict | None = None
    result: dict | None = None
    tool_uses: list[dict] = field(default_factory=list)    # {id, name, input}
    tool_errors: set[str] = field(default_factory=set)     # tool_use ids whose result was an error
    hook_events: list[dict] = field(default_factory=list)  # raw hook lifecycle events
    hook_feedback: list[str] = field(default_factory=list) # Stop feedback shown to the model
    rate_limits: list[dict] = field(default_factory=list)  # rate_limit_info of each rate_limit_event
    bad_lines: int = 0

    @property
    def tools(self) -> list[str]:
        return list((self.init or {}).get("tools") or [])

    @property
    def listed_skills(self) -> list[str]:
        return [s if isinstance(s, str) else str(s.get("name")) for s in (self.init or {}).get("skills") or []]

    def skill_calls(self) -> list[dict]:
        out = []
        for use in self.tool_uses:
            if use["name"] == "Skill":
                name = str(use["input"].get("skill") or use["input"].get("command") or "").lstrip("/")
                out.append({"skill": name.split()[0] if name else "", "ok": use["id"] not in self.tool_errors})
        return out

    def written_paths(self) -> list[str]:
        return [str(u["input"].get("file_path")) for u in self.tool_uses
                if u["name"] in ("Write", "Edit") and u["input"].get("file_path")]

    def hooks_seen(self) -> set[str]:
        return {_hook_event_name(e) for e in self.hook_events} - {""}

    def contexts(self, hook: str) -> list[str]:
        """additionalContext returned by each run of a hook. One event repeats it (output and stdout)."""
        return [text for event in self.hook_events if _hook_event_name(event) == hook
                for text in dict.fromkeys(_additional_contexts(event))]

    def injected_contexts(self) -> list[str]:
        return self.contexts("UserPromptSubmit")


def _hook_event_name(event: dict) -> str:
    return str(event.get("hook_event") or event.get("hook_event_name") or event.get("hook_name") or "").split(":")[0]


def _additional_contexts(value, depth: int = 0) -> list[str]:
    """Find additionalContext at any depth, including inside JSON carried as a string (hook stdout)."""
    if depth > 8:
        return []
    if isinstance(value, dict):
        out = [value["additionalContext"]] if isinstance(value.get("additionalContext"), str) else []
        for key, item in value.items():
            if key != "additionalContext":
                out += _additional_contexts(item, depth + 1)
        return out
    if isinstance(value, list):
        return [t for item in value for t in _additional_contexts(item, depth + 1)]
    if isinstance(value, str) and "additionalContext" in value:
        try:
            return _additional_contexts(json.loads(value), depth + 1)
        except ValueError:
            return []
    return []


def parse_stream(path: Path) -> Stream:
    stream = Stream()
    seen: set[str] = set()
    if not path.exists():
        return stream
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except ValueError:
            stream.bad_lines += 1
            continue
        if not isinstance(event, dict):
            continue
        kind, subtype = event.get("type"), str(event.get("subtype") or "")
        if kind == "system" and subtype == "init":
            stream.init = stream.init or event
        elif kind == "result":
            stream.result = event
        elif kind == "rate_limit_event":
            stream.rate_limits.append(event.get("rate_limit_info") or {})
        elif "hook" in subtype and kind == "system":
            stream.hook_events.append(event)
        elif kind in ("assistant", "user"):
            content = (event.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and block.get("id") not in seen:
                    seen.add(block.get("id"))
                    stream.tool_uses.append({"id": block.get("id"), "name": block.get("name"),
                                             "input": block.get("input") or {}})
                elif block.get("type") == "tool_result" and block.get("is_error"):
                    stream.tool_errors.add(block.get("tool_use_id"))
                elif (event.get("hook_feedback") or {}).get("event") == "Stop" and block.get("type") == "text":
                    stream.hook_feedback.append(block.get("text") or "")
    return stream


def usage_of(stream: Stream) -> dict | None:
    """Usage comes only from the result event; assistant events repeat it once per content block."""
    if not stream.result:
        return None
    usage = stream.result.get("usage") or {}
    fresh = int(usage.get("input_tokens") or 0)
    created = int(usage.get("cache_creation_input_tokens") or 0)
    read = int(usage.get("cache_read_input_tokens") or 0)
    return {
        "input_tokens": fresh, "cache_creation_tokens": created, "cache_read_tokens": read,
        "total_input_tokens": fresh + created + read,
        "output_tokens": int(usage.get("output_tokens") or 0),
        "cost_usd": stream.result.get("total_cost_usd"),
        "turns": stream.result.get("num_turns"),
        "duration_ms": stream.result.get("duration_ms"),
    }
