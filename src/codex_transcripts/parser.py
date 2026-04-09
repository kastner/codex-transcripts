from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from json import JSONDecodeError
from pathlib import Path
from typing import Any


SESSION_ID_RE = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")
COMMIT_PATTERN = re.compile(r"\[[^\]\n]+ ([0-9a-f]{7,})\]")
INJECTED_USER_PREFIXES = (
    "# AGENTS.md instructions",
    "<environment_context>",
    "<turn_aborted>",
)


@dataclass
class SessionListItem:
    session_id: str
    title: str
    path: Path
    updated_at: str | None
    started_at: str | None
    summary: str


@dataclass
class PromptSummary:
    number: int
    text: str
    timestamp: str | None
    page_number: int = 1
    tool_calls: int = 0
    assistant_messages: int = 0
    reasoning_items: int = 0


@dataclass
class Event:
    sequence: int
    kind: str
    title: str
    text: str
    timestamp: str | None
    role: str | None = None
    phase: str | None = None
    prompt_number: int = 0
    page_number: int = 1
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class SessionTranscript:
    session_id: str
    title: str
    path: Path
    started_at: str | None = None
    updated_at: str | None = None
    cwd: str | None = None
    originator: str | None = None
    cli_version: str | None = None
    source: str | None = None
    model: str | None = None
    model_provider: str | None = None
    effort: str | None = None
    prompt_count: int = 0
    message_count: int = 0
    tool_call_count: int = 0
    reasoning_count: int = 0
    commentary_count: int = 0
    commit_count: int = 0
    total_pages: int = 1
    total_token_usage: dict[str, Any] | None = None
    events: list[Event] = field(default_factory=list)
    prompts: list[PromptSummary] = field(default_factory=list)

    @property
    def summary(self) -> str:
        if self.prompts:
            return self.prompts[0].text
        return "(no prompt found)"


def session_id_from_path(path: Path) -> str | None:
    match = SESSION_ID_RE.search(path.name)
    return match.group(1) if match else None


def slugify(value: str) -> str:
    lowered = value.lower()
    collapsed = re.sub(r"[^a-z0-9]+", "-", lowered)
    return collapsed.strip("-") or "session"


def load_session_index(index_path: Path) -> dict[str, dict[str, str]]:
    items: dict[str, dict[str, str]] = {}
    if not index_path.exists():
        return items
    for line in index_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        payload = json.loads(line)
        session_id = payload.get("id")
        if session_id:
            items[session_id] = payload
    return items


def discover_session_files(source_dirs: list[Path]) -> dict[str, Path]:
    discovered: dict[str, Path] = {}
    for source_dir in source_dirs:
        if not source_dir.exists():
            continue
        for path in source_dir.rglob("*.jsonl"):
            session_id = session_id_from_path(path)
            if not session_id:
                continue
            existing = discovered.get(session_id)
            if existing is None or path.stat().st_mtime > existing.stat().st_mtime:
                discovered[session_id] = path
    return discovered


def collect_sessions(
    source_dirs: list[Path],
    index_map: dict[str, dict[str, str]],
    limit: int | None = None,
) -> list[SessionListItem]:
    items: list[SessionListItem] = []
    for session_id, path in discover_session_files(source_dirs).items():
        meta = index_map.get(session_id, {})
        title = meta.get("thread_name") or path.stem
        updated_at = meta.get("updated_at")
        started_at = None
        summary = "(no prompt found)"
        try:
            session = load_session(path, title=title)
            started_at = session.started_at
            summary = session.summary
            if not meta.get("thread_name") and summary != "(no prompt found)":
                title = summary
            if not updated_at:
                updated_at = session.updated_at
        except Exception:
            started_at = None
        items.append(
            SessionListItem(
                session_id=session_id,
                title=title,
                path=path,
                updated_at=updated_at,
                started_at=started_at,
                summary=summary,
            )
        )
    items.sort(key=lambda item: item.updated_at or item.started_at or "", reverse=True)
    if limit is not None:
        return items[:limit]
    return items


def find_session_path(
    selector: str,
    source_dirs: list[Path],
    index_map: dict[str, dict[str, str]],
) -> Path:
    selector_path = Path(selector).expanduser()
    if selector_path.exists():
        return selector_path

    sessions = collect_sessions(source_dirs, index_map)
    exact_matches = [item for item in sessions if item.session_id == selector]
    if exact_matches:
        return exact_matches[0].path

    prefix_matches = [item for item in sessions if item.session_id.startswith(selector)]
    if len(prefix_matches) == 1:
        return prefix_matches[0].path

    title_matches = [
        item for item in sessions if selector.lower() in item.title.lower()
    ]
    if len(title_matches) == 1:
        return title_matches[0].path

    raise FileNotFoundError(f"Could not resolve session selector: {selector}")


def resolve_session_title(
    path: Path,
    index_map: dict[str, dict[str, str]] | None = None,
    transcript: SessionTranscript | None = None,
) -> str:
    session_id = session_id_from_path(path)
    if index_map and session_id:
        thread_name = index_map.get(session_id, {}).get("thread_name")
        if thread_name:
            return thread_name
    if transcript and transcript.summary != "(no prompt found)":
        return transcript.summary
    return path.stem


def load_session(path: Path, title: str | None = None) -> SessionTranscript:
    path = path.expanduser().resolve()
    lines = path.read_text(encoding="utf-8").splitlines()
    session_id = session_id_from_path(path) or path.stem
    transcript = SessionTranscript(
        session_id=session_id,
        title=title or path.stem,
        path=path,
    )

    current_prompt = 0
    call_names: dict[str, str] = {}
    call_events: dict[str, Event] = {}
    commit_hashes: set[str] = set()

    for sequence, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except JSONDecodeError as ex:
            transcript.events.append(
                Event(
                    sequence=sequence,
                    kind="lifecycle",
                    title="Malformed transcript line skipped",
                    text=str(ex),
                    timestamp=None,
                    prompt_number=current_prompt,
                )
            )
            continue
        record_type = record.get("type")
        timestamp = record.get("timestamp")
        transcript.updated_at = timestamp or transcript.updated_at

        if record_type == "session_meta":
            payload = record.get("payload", {})
            transcript.session_id = payload.get("id", transcript.session_id)
            transcript.started_at = payload.get("timestamp", transcript.started_at)
            transcript.cwd = payload.get("cwd", transcript.cwd)
            transcript.originator = payload.get("originator", transcript.originator)
            transcript.cli_version = payload.get("cli_version", transcript.cli_version)
            transcript.source = payload.get("source", transcript.source)
            transcript.model_provider = payload.get(
                "model_provider", transcript.model_provider
            )
            continue

        if record_type == "turn_context":
            payload = record.get("payload", {})
            transcript.model = payload.get("model", transcript.model)
            transcript.effort = payload.get("effort", transcript.effort)
            continue

        if record_type == "event_msg":
            payload = record.get("payload", {})
            event_kind = payload.get("type")
            if event_kind == "token_count":
                info = payload.get("info") or {}
                if info.get("total_token_usage"):
                    transcript.total_token_usage = info["total_token_usage"]
                continue
            if event_kind == "turn_aborted":
                transcript.events.append(
                    Event(
                        sequence=sequence,
                        kind="lifecycle",
                        title="Turn aborted",
                        text=payload.get("reason", "interrupted"),
                        timestamp=timestamp,
                        prompt_number=current_prompt,
                    )
                )
                continue
            continue

        if record_type != "response_item":
            continue

        payload = record.get("payload", {})
        payload_type = payload.get("type")

        if payload_type == "message":
            role = payload.get("role")
            phase = payload.get("phase")
            images: list[str] = []
            message_text = extract_message_text(
                payload.get("content", []), images=images
            )
            if not message_text.strip() and not images:
                continue

            is_prompt = role == "user" and not _is_injected_user_message(message_text)
            if is_prompt:
                current_prompt += 1
                transcript.prompt_count += 1
                transcript.prompts.append(
                    PromptSummary(
                        number=current_prompt,
                        text=summarize_text(message_text) if message_text.strip() else "(image)",
                        timestamp=timestamp,
                    )
                )

            prompt_number = current_prompt
            if role == "assistant" and phase == "commentary":
                transcript.commentary_count += 1

            meta: dict[str, Any] = {"injected": role == "user" and not is_prompt}
            if images:
                meta["images"] = images

            transcript.message_count += 1
            transcript.events.append(
                Event(
                    sequence=sequence,
                    kind="message",
                    title=message_title(role, phase, message_text),
                    text=message_text,
                    timestamp=timestamp,
                    role=role,
                    phase=phase,
                    prompt_number=prompt_number,
                    meta=meta,
                )
            )
            if role == "assistant" and current_prompt > 0:
                transcript.prompts[current_prompt - 1].assistant_messages += 1
            continue

        if payload_type == "reasoning":
            reasoning_text = extract_reasoning_summary(payload)
            if not reasoning_text:
                continue
            transcript.reasoning_count += 1
            transcript.events.append(
                Event(
                    sequence=sequence,
                    kind="reasoning",
                    title="Reasoning summary",
                    text=reasoning_text,
                    timestamp=timestamp,
                    prompt_number=current_prompt,
                )
            )
            if current_prompt > 0:
                transcript.prompts[current_prompt - 1].reasoning_items += 1
            continue

        if payload_type in ("function_call", "custom_tool_call"):
            tool_name = payload.get("name", "tool")
            call_id = payload.get("call_id")
            # custom_tool_call uses "input" instead of "arguments"
            arguments = payload.get("arguments") or payload.get("input", "")
            if call_id:
                call_names[call_id] = tool_name
            tool_meta = parse_tool_call_meta(tool_name, arguments)
            transcript.tool_call_count += 1
            event = Event(
                sequence=sequence,
                kind="tool_call",
                title=tool_meta["title"],
                text=stringify_text(arguments),
                timestamp=timestamp,
                prompt_number=current_prompt,
                meta=tool_meta,
            )
            transcript.events.append(event)
            if call_id:
                call_events[call_id] = event
            if current_prompt > 0:
                transcript.prompts[current_prompt - 1].tool_calls += 1
            continue

        if payload_type in ("function_call_output", "custom_tool_call_output"):
            call_id = payload.get("call_id", "")
            tool_name = call_names.get(call_id, "tool")
            output_text = stringify_text(payload.get("output", ""))
            commit_hashes.update(COMMIT_PATTERN.findall(output_text))
            if (
                tool_name == "exec_command"
                and call_id in call_events
                and call_events[call_id].meta.get("tool_name") == "exec_command"
            ):
                command_event = call_events[call_id]
                existing_output = command_event.meta.get("output_text", "")
                command_event.meta["output_text"] = merge_output_text(
                    existing_output, output_text
                )
                if timestamp:
                    command_event.meta["completed_at"] = timestamp
                continue
            transcript.events.append(
                Event(
                    sequence=sequence,
                    kind="tool_output",
                    title=tool_output_title(tool_name, output_text),
                    text=output_text,
                    timestamp=timestamp,
                    prompt_number=current_prompt,
                    meta={"tool_name": tool_name},
                )
            )
            continue

    if not title or title == path.stem:
        transcript.title = (
            transcript.summary if transcript.summary != "(no prompt found)" else path.stem
        )
    transcript.commit_count = len(commit_hashes)
    apply_pagination(transcript)
    return transcript


def apply_pagination(transcript: SessionTranscript, prompts_per_page: int = 5) -> None:
    total_pages = max(1, math.ceil(max(transcript.prompt_count, 1) / prompts_per_page))
    for event in transcript.events:
        if event.prompt_number <= 0:
            event.page_number = 1
        else:
            event.page_number = ((event.prompt_number - 1) // prompts_per_page) + 1
    for prompt in transcript.prompts:
        prompt.page_number = ((prompt.number - 1) // prompts_per_page) + 1
    transcript.total_pages = total_pages


def extract_message_text(
    content: list[dict[str, Any]],
    images: list[str] | None = None,
) -> str:
    parts: list[str] = []
    for block in content:
        block_type = block.get("type")
        if block_type in {"input_text", "output_text", "text"}:
            text = block.get("text", "")
            # Filter out <image>/<image> wrapper tags around image blocks
            if text and text.strip() not in ("<image>", "</image>"):
                parts.append(text)
        elif block_type in {"image", "input_image"}:
            image_url = block.get("image_url", "")
            if image_url and images is not None:
                images.append(image_url)
        elif isinstance(block, dict):
            parts.append(pretty_json(block))
    return "\n\n".join(part for part in parts if part).strip()


def extract_reasoning_summary(payload: dict[str, Any]) -> str:
    summary = payload.get("summary") or []
    parts: list[str] = []
    for item in summary:
        if item.get("type") == "summary_text" and item.get("text"):
            parts.append(item["text"])
    return "\n\n".join(parts).strip()


def pretty_json(value: Any) -> str:
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return ""
        try:
            parsed = json.loads(stripped)
        except json.JSONDecodeError:
            return value
        return json.dumps(parsed, indent=2, sort_keys=True)
    return json.dumps(value, indent=2, sort_keys=True)


def stringify_text(value: Any) -> str:
    if isinstance(value, str):
        return pretty_json(value)
    if value is None:
        return ""
    return pretty_json(value)


def parse_tool_call_meta(tool_name: str, arguments: Any) -> dict[str, Any]:
    meta: dict[str, Any] = {"tool_name": tool_name, "display_name": tool_name}
    parsed_arguments: dict[str, Any] | None = None

    if isinstance(arguments, str):
        try:
            maybe = json.loads(arguments)
            if isinstance(maybe, dict):
                parsed_arguments = maybe
        except json.JSONDecodeError:
            parsed_arguments = None
    elif isinstance(arguments, dict):
        parsed_arguments = arguments

    if tool_name == "exec_command":
        command = ""
        if parsed_arguments:
            command = str(parsed_arguments.get("cmd", "")).strip()
            meta["shell"] = parsed_arguments.get("shell")
            meta["workdir"] = parsed_arguments.get("workdir")
        meta["command"] = command
        meta["display_name"] = "Command run"
        meta["title"] = "Command run"
        meta["subtitle"] = command or "exec_command"
        if looks_like_file_change_command(command):
            meta["display_name"] = "File change"
            meta["title"] = "File change"
            meta["subtitle"] = command or "filesystem change"
            meta["is_file_change"] = True
        return meta

    if tool_name in {"apply_patch", "edit_file", "write_file"}:
        meta["display_name"] = "File change"
        meta["title"] = "File change"
        meta["subtitle"] = stringify_text(arguments)
        meta["is_file_change"] = True
        return meta

    meta["title"] = f"Tool call: {tool_name}"
    meta["subtitle"] = stringify_text(arguments)
    return meta


def looks_like_file_change_command(command: str) -> bool:
    lowered = command.lower()
    patterns = (
        "apply_patch",
        "cat >",
        "cat >>",
        "tee ",
        "touch ",
        "mkdir ",
        "mv ",
        "cp ",
        "rm ",
        "rm -",
        "sed -i",
        "perl -pi",
        "git init",
        "git commit",
        "git add",
    )
    return any(pattern in lowered for pattern in patterns)


def merge_output_text(existing: str, new_text: str) -> str:
    if not existing:
        return new_text
    if not new_text:
        return existing
    return f"{existing.rstrip()}\n\n{new_text.lstrip()}"


def tool_output_title(tool_name: str, output_text: str) -> str:
    if tool_name == "exec_command":
        return "Command output"
    return f"Tool output: {tool_name}"


def summarize_text(text: str, max_chars: int = 180) -> str:
    collapsed = " ".join(text.split())
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 3] + "..."


def message_title(role: str | None, phase: str | None, text: str) -> str:
    if role == "assistant" and phase == "commentary":
        return "Assistant update"
    if role == "developer":
        return "Developer instructions"
    if role == "user" and _is_injected_user_message(text):
        return "Injected context"
    if role == "user":
        return "User prompt"
    if role == "assistant":
        return "Assistant response"
    return role or "Message"


def _is_injected_user_message(text: str) -> bool:
    stripped = text.strip()
    return any(stripped.startswith(prefix) for prefix in INJECTED_USER_PREFIXES)


def format_iso_timestamp(value: str | None) -> str | None:
    if not value:
        return None
    try:
        normalized = value.replace("Z", "+00:00")
        return datetime.fromisoformat(normalized).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return value
