from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path
from typing import Any

import markdown
from jinja2 import Environment, PackageLoader, select_autoescape

from .parser import (
    Event,
    SessionListItem,
    SessionTranscript,
    format_iso_timestamp,
    slugify,
)


_markdown_extensions = ["fenced_code", "tables", "sane_lists"]
_jinja = Environment(
    loader=PackageLoader("codex_transcripts", "templates"),
    autoescape=select_autoescape(["html"]),
)

CSS = """
:root {
  --bg: #0b0d12;
  --surface: #12151c;
  --surface-raised: #181c26;
  --surface-hover: #1e2330;
  --ink: #e2e8f0;
  --ink-secondary: #94a3b8;
  --muted: #64748b;
  --dim: #475569;
  --line: #1c2030;
  --line-bright: #252b3b;
  --accent: #e8a04e;
  --accent-dim: rgba(232, 160, 78, 0.10);
  --link: #38bdf8;
  --link-hover: #7dd3fc;
  --code-bg: #090b0f;
  --code-ink: #b0bcc8;
  --code-border: #181c26;
  --user-accent: #eab308;
  --user-bg: rgba(234, 179, 8, 0.05);
  --assistant-accent: #10b981;
  --assistant-bg: rgba(16, 185, 129, 0.05);
  --commentary-accent: #3b82f6;
  --commentary-bg: rgba(59, 130, 246, 0.05);
  --reasoning-accent: #f97316;
  --reasoning-bg: rgba(249, 115, 22, 0.05);
  --tool-accent: #a78bfa;
  --tool-bg: rgba(167, 139, 250, 0.05);
  --tool-output-accent: #64748b;
  --tool-output-bg: rgba(100, 116, 139, 0.03);
  --file-accent: #f59e0b;
  --file-bg: rgba(245, 158, 11, 0.05);
  --lifecycle-accent: #ef4444;
  --lifecycle-bg: rgba(239, 68, 68, 0.05);
  --radius: 6px;
  --radius-sm: 4px;
  --font-mono: "JetBrains Mono", "Fira Code", "SF Mono", "Cascadia Code", monospace;
  --font-sans: "IBM Plex Sans", "Inter", system-ui, -apple-system, sans-serif;
}

*, *::before, *::after { box-sizing: border-box; margin: 0; }

body {
  background: var(--bg);
  color: var(--ink);
  font-family: var(--font-sans);
  font-size: 12.5px;
  line-height: 1.55;
  -webkit-font-smoothing: antialiased;
  -moz-osx-font-smoothing: grayscale;
}
body::before {
  content: "";
  display: block;
  height: 3px;
  background: var(--accent);
}
::selection {
  background: var(--accent);
  color: var(--bg);
}

.container {
  max-width: 1120px;
  margin: 0 auto;
  padding: 28px 48px 60px;
}
.shell { display: grid; gap: 16px; }

h1, h2, h3 {
  margin: 0;
}
h1 {
  font-family: var(--font-sans);
  font-size: clamp(1.12rem, 1.8vw, 1.4rem);
  font-weight: 650;
  letter-spacing: -0.02em;
  line-height: 1.28;
  overflow-wrap: anywhere;
}
h2 {
  font-family: var(--font-mono);
  font-size: 0.66rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.12em;
  color: var(--muted);
}
a {
  color: var(--link);
  text-decoration: none;
}
a:hover { color: var(--link-hover); }
code {
  font-family: var(--font-mono);
  font-size: 0.9em;
}

.lede {
  color: var(--muted);
  font-size: 0.84rem;
  line-height: 1.45;
}
.lede code {
  background: var(--surface-raised);
  border: 1px solid var(--line);
  padding: 1px 5px;
  border-radius: var(--radius-sm);
  color: var(--ink-secondary);
}
.subtle {
  color: var(--muted);
  font-size: 0.78rem;
}

.chip-row { display: flex; flex-wrap: wrap; gap: 6px; }
.chip {
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border-radius: 3px;
  background: var(--surface-raised);
  border: 1px solid var(--line);
  color: var(--dim);
  font-family: var(--font-mono);
  font-size: 0.68rem;
  letter-spacing: 0.02em;
}

.toolbar {
  display: grid;
  gap: 14px;
  padding: 18px 20px;
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
}
.toolbar-main {
  display: grid;
  gap: 8px;
  min-width: 0;
}
.toolbar-stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(120px, 1fr));
  gap: 6px;
}
.toolbar-bar {
  display: flex;
  flex-wrap: wrap;
  justify-content: space-between;
  gap: 10px 14px;
  align-items: center;
}
.summary-card, .meta-card {
  background: var(--surface-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  padding: 10px 12px;
  min-width: 0;
}
.summary-label, .meta-label {
  font-family: var(--font-mono);
  font-size: 0.6rem;
  text-transform: uppercase;
  letter-spacing: 0.1em;
  color: var(--dim);
}
.summary-value, .meta-value {
  margin-top: 2px;
  font-family: var(--font-mono);
  font-size: 0.78rem;
  color: var(--ink-secondary);
  word-break: break-word;
}
.summary-value strong {
  font-size: 1rem;
  color: var(--accent);
}

.layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(280px, 320px);
  gap: 16px;
  align-items: start;
}
.layout > * { min-width: 0; }
.panel {
  background: var(--surface);
  border: 1px solid var(--line);
  border-radius: var(--radius);
  padding: 18px;
  min-width: 0;
}
.panel-sticky {
  position: sticky;
  top: 16px;
}
.stack { display: grid; gap: 16px; }
.section-title {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
  padding-bottom: 10px;
  border-bottom: 1px solid var(--line);
}

.prompt-list, .session-list { display: grid; gap: 6px; }
.timeline { display: grid; gap: 8px; }
.prompt-card, .session-card {
  background: var(--surface-raised);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  padding: 12px 14px;
  min-width: 0;
  overflow: hidden;
}
.prompt-card:hover, .session-card:hover {
  border-color: var(--line-bright);
  background: var(--surface-hover);
}
.prompt-card p, .session-card p {
  margin-top: 4px;
  color: var(--muted);
  font-size: 0.82rem;
  line-height: 1.45;
  overflow-wrap: anywhere;
}
.prompt-card-link {
  display: block;
  color: inherit;
}
.prompt-card-link:hover {
  color: inherit;
}
.prompt-link {
  font-family: var(--font-mono);
  font-weight: 600;
  font-size: 0.8rem;
  color: var(--link);
  overflow-wrap: anywhere;
}
.prompt-meta, .session-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 12px;
  margin-top: 6px;
  font-family: var(--font-mono);
  font-size: 0.68rem;
  color: var(--dim);
}
.prompt-meta span::before, .session-meta span::before {
  content: "\\00b7";
  margin-right: 5px;
  color: var(--line-bright);
}
.prompt-meta span:first-child::before, .session-meta span:first-child::before {
  content: none;
}

.pagination {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
.pagination a, .pagination span {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 30px;
  height: 30px;
  padding: 0 8px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--line);
  background: var(--surface-raised);
  color: var(--muted);
  font-family: var(--font-mono);
  font-size: 0.72rem;
}
.pagination .current {
  background: var(--accent);
  color: var(--bg);
  border-color: var(--accent);
  font-weight: 700;
}

.toolbar-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.button {
  appearance: none;
  border: 1px solid var(--line);
  background: var(--surface-raised);
  color: var(--muted);
  border-radius: var(--radius-sm);
  padding: 5px 12px;
  font-family: var(--font-mono);
  font-size: 0.7rem;
  text-transform: uppercase;
  cursor: pointer;
}
.button:hover {
  border-color: var(--accent);
  color: var(--accent);
  background: var(--accent-dim);
}

.event {
  border-radius: var(--radius);
  overflow: hidden;
  background: var(--surface);
  border: 1px solid var(--line);
}
.event.user {
  background: var(--user-bg);
  border-left: 3px solid var(--user-accent);
}
.event.assistant,
.event.commentary {
  background: transparent;
  border: none;
}
.event.tool-call,
.event.tool-output {
  background: var(--surface-raised);
}
.event.file-change {
  background: var(--file-bg);
  border: 1px solid rgba(245, 158, 11, 0.12);
}
.event.reasoning {
  background: var(--reasoning-bg);
  border: 1px solid rgba(249, 115, 22, 0.10);
}
.event.lifecycle {
  background: var(--lifecycle-bg);
  border: 1px solid rgba(239, 68, 68, 0.10);
}

.event-details { overflow: hidden; }
.event-details summary {
  list-style: none;
  cursor: pointer;
  padding: 10px 14px 10px 16px;
  user-select: none;
}
.event-details summary::-webkit-details-marker { display: none; }
.event-details[open] summary {
  border-bottom: 1px solid var(--line);
}
.event.assistant .event-details summary,
.event.commentary .event-details summary {
  padding: 4px 0;
}
.event.assistant .event-details[open] summary,
.event.commentary .event-details[open] summary {
  border-bottom: none;
}

.event-header {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: flex-start;
}
.event-header-main {
  min-width: 0;
  flex: 1;
}
.event-title {
  font-family: var(--font-mono);
  font-size: 0.78rem;
  font-weight: 600;
  color: var(--ink);
}
.event-subtitle {
  margin-top: 2px;
  color: var(--dim);
  font-family: var(--font-mono);
  font-size: 0.7rem;
  overflow-wrap: anywhere;
  white-space: normal;
}
.event.assistant .event-title,
.event.commentary .event-title {
  font-size: 0.66rem;
  font-weight: 500;
  color: var(--muted);
  text-transform: uppercase;
  letter-spacing: 0.08em;
}
.event-time {
  font-family: var(--font-mono);
  font-size: 0.68rem;
  color: var(--dim);
  white-space: nowrap;
}

.event-title::before {
  font-family: var(--font-mono);
  margin-right: 8px;
}
.event.user .event-title::before { content: "\\25CF"; color: var(--user-accent); font-size: 0.5rem; vertical-align: 2px; }
.event.assistant .event-title::before { content: "\\25C6"; color: var(--assistant-accent); font-size: 0.55rem; vertical-align: 1px; }
.event.commentary .event-title::before { content: "\\25C6"; color: var(--commentary-accent); font-size: 0.55rem; vertical-align: 1px; }
.event.tool-call .event-title::before { content: ">_"; color: var(--tool-accent); font-size: 0.72rem; font-weight: 700; }
.event.tool-output .event-title::before { content: "\\2192"; color: var(--tool-output-accent); font-size: 0.72rem; }
.event.file-change .event-title::before {
  content: "";
  display: inline-block;
  width: 0.92rem;
  height: 0.92rem;
  margin-right: 8px;
  vertical-align: -0.14rem;
  background-repeat: no-repeat;
  background-position: center;
  background-size: contain;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='%23f59e0b' stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpath d='M4 20h4l10.5-10.5a2.12 2.12 0 0 0-4-4L4 16v4z'/%3E%3Cpath d='M13.5 6.5l4 4'/%3E%3Cpath d='M8 4h-1.5A2.5 2.5 0 0 0 4 6.5v11A2.5 2.5 0 0 0 6.5 20H17'/%3E%3C/svg%3E");
}
.event.reasoning .event-title::before { content: "\\25C7"; color: var(--reasoning-accent); font-size: 0.7rem; }
.event.lifecycle .event-title::before { content: "\\25CF"; color: var(--lifecycle-accent); font-size: 0.5rem; vertical-align: 2px; }

.event-body {
  padding: 12px 16px 14px;
  font-size: 0.82rem;
  line-height: 1.65;
  color: var(--ink-secondary);
}
.event.assistant .event-body,
.event.commentary .event-body {
  padding: 4px 0 14px;
  font-size: 0.95rem;
  color: var(--ink);
  line-height: 1.72;
}
.event.user .event-body {
  font-size: 0.9rem;
  color: var(--ink);
}
.event.tool-call .event-body,
.event.tool-output .event-body,
.event.file-change .event-body {
  padding: 10px 14px 12px;
  font-size: 0.78rem;
}
.event.reasoning .event-body,
.event.lifecycle .event-body {
  padding: 10px 14px 12px;
  font-size: 0.8rem;
}
.event-body p:first-child { margin-top: 0; }
.event-body p:last-child { margin-bottom: 0; }

pre {
  background: var(--code-bg);
  color: var(--code-ink);
  padding: 12px 14px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--code-border);
  overflow-x: auto;
  white-space: pre-wrap;
  word-break: break-word;
  margin: 6px 0;
  font-size: 0.76rem;
  line-height: 1.6;
}
.event-image {
  display: block;
  max-width: 100%;
  height: auto;
  border-radius: var(--radius);
  border: 1px solid var(--line);
  margin: 6px 0 10px;
}
.event-body code:not(pre code) {
  background: rgba(255, 255, 255, 0.06);
  border: 1px solid rgba(255, 255, 255, 0.04);
  padding: 1px 4px;
  border-radius: 3px;
  color: var(--accent);
}
.event-body img {
  display: block;
  max-width: 100%;
  height: auto;
  border-radius: var(--radius-sm);
  border: 1px solid var(--line);
  margin: 10px 0;
}
.event-body img[src^="data:image"] {
  max-width: min(320px, 100%);
  max-height: 220px;
  object-fit: contain;
}
.event-section-label {
  margin: 0 0 6px;
  font-family: var(--font-mono);
  font-size: 0.64rem;
  text-transform: uppercase;
  letter-spacing: 0.08em;
  color: var(--dim);
}
.tool-meta-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}
.tool-meta-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-width: 0;
  padding: 3px 8px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.03);
  border: 1px solid var(--line);
  color: var(--ink-secondary);
  font-family: var(--font-mono);
  font-size: 0.67rem;
}
.tool-meta-item strong {
  color: var(--dim);
  font-weight: 500;
}

table.meta-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.78rem;
}
table.meta-table td {
  border-top: 1px solid var(--line);
  padding: 7px 0;
  vertical-align: top;
}
table.meta-table tr:first-child td {
  border-top: 0;
  padding-top: 0;
}
table.meta-table td:first-child {
  width: 88px;
  font-family: var(--font-mono);
  font-size: 0.66rem;
  text-transform: uppercase;
  color: var(--dim);
  padding-right: 10px;
  white-space: nowrap;
}
table.meta-table td:last-child {
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
  font-family: var(--font-mono);
  font-size: 0.74rem;
}

.archive-header {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: 12px;
}

.event-body table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.78rem;
  margin: 8px 0;
}
.event-body th, .event-body td {
  padding: 6px 8px;
  border: 1px solid var(--line);
  text-align: left;
}
.event-body th {
  background: var(--surface-raised);
  font-size: 0.72rem;
  text-transform: uppercase;
  color: var(--muted);
}

@media (max-width: 1180px) {
  .toolbar-stats { grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); }
}
@media (max-width: 980px) {
  .layout { grid-template-columns: 1fr; }
  .panel-sticky { position: static; }
}
@media (max-width: 720px) {
  .container { padding: 22px 18px 44px; }
  .toolbar { padding: 16px; }
  .toolbar-stats { grid-template-columns: repeat(2, minmax(92px, 1fr)); }
  .event-header { flex-direction: column; align-items: flex-start; gap: 4px; }
  .toolbar-bar { align-items: flex-start; }
}
"""


def render_session(transcript: SessionTranscript, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    pages = build_pages(transcript)

    index_html = _jinja.get_template("index.html").render(
        css=CSS,
        transcript=transcript,
        prompts=transcript.prompts,
        meta_rows=session_meta_rows(transcript),
        token_rows=token_rows(transcript),
    )
    (output_dir / "index.html").write_text(index_html, encoding="utf-8")

    for page_number, events in pages.items():
        page_html = _jinja.get_template("page.html").render(
            css=CSS,
            transcript=transcript,
            page_number=page_number,
            total_pages=transcript.total_pages,
            events=render_events(events),
            pagination=pagination_items(page_number, transcript.total_pages),
        )
        (output_dir / f"page-{page_number:03d}.html").write_text(
            page_html, encoding="utf-8"
        )
    return output_dir / "index.html"


def render_archive(sessions: list[SessionListItem], output_dir: Path) -> None:
    session_rows = [
        {
            "title": item.title,
            "summary": item.summary,
            "session_id": item.session_id,
            "updated_at": format_iso_timestamp(item.updated_at)
            or format_iso_timestamp(item.started_at),
            "path": str(item.path),
            "href": f"{slugify(item.title)}-{item.session_id[:8]}/index.html",
        }
        for item in sessions
    ]
    archive_html = _jinja.get_template("master_index.html").render(
        css=CSS,
        sessions=session_rows,
    )
    (output_dir / "index.html").write_text(archive_html, encoding="utf-8")


def build_pages(transcript: SessionTranscript) -> dict[int, list[Event]]:
    pages: dict[int, list[Event]] = {
        page_num: [] for page_num in range(1, transcript.total_pages + 1)
    }
    for event in transcript.events:
        pages.setdefault(event.page_number, []).append(event)
    return pages


def session_meta_rows(transcript: SessionTranscript) -> list[tuple[str, str]]:
    return [
        ("Session ID", transcript.session_id),
        ("Title", transcript.title),
        ("Started", format_iso_timestamp(transcript.started_at) or "Unknown"),
        ("Updated", format_iso_timestamp(transcript.updated_at) or "Unknown"),
        ("CWD", transcript.cwd or "Unknown"),
        ("Origin", transcript.originator or "Unknown"),
        ("CLI", transcript.cli_version or "Unknown"),
        ("Model", transcript.model or "Unknown"),
        ("Effort", transcript.effort or "Unknown"),
        ("Source file", str(transcript.path)),
    ]


def token_rows(transcript: SessionTranscript) -> list[tuple[str, str]]:
    usage = transcript.total_token_usage or {}
    rows: list[tuple[str, str]] = []
    for key in (
        "input_tokens",
        "cached_input_tokens",
        "output_tokens",
        "reasoning_output_tokens",
        "total_tokens",
    ):
        if key in usage:
            rows.append((key.replace("_", " ").title(), f"{usage[key]:,}"))
    return rows


def render_events(events: list[Event]) -> list[dict[str, Any]]:
    rendered: list[dict[str, Any]] = []
    previous_timestamp: datetime | None = None
    for event in events:
        item = render_event(event)
        current_timestamp = parse_iso_datetime(event.timestamp)
        completed_timestamp = parse_iso_datetime(event.meta.get("completed_at"))
        effective_end = completed_timestamp or current_timestamp
        if current_timestamp and completed_timestamp:
            item["elapsed"] = format_elapsed(
                max(0.0, (completed_timestamp - current_timestamp).total_seconds())
            )
        elif current_timestamp and previous_timestamp:
            item["elapsed"] = format_elapsed(
                max(0.0, (current_timestamp - previous_timestamp).total_seconds())
            )
        else:
            item["elapsed"] = None
        if effective_end:
            previous_timestamp = effective_end
        rendered.append(item)
    return rendered


def render_event(event: Event) -> dict[str, Any]:
    css_class = {
        ("message", "user"): "user",
        ("message", "assistant"): "assistant",
        ("reasoning", None): "reasoning",
        ("tool_call", None): "tool-call",
        ("tool_output", None): "tool-output",
        ("lifecycle", None): "lifecycle",
    }.get((event.kind, event.role), "")

    if event.phase == "commentary":
        css_class = "commentary"
    if event.meta.get("injected"):
        css_class = "tool-output"
    if event.meta.get("is_file_change"):
        css_class = "file-change"

    is_command = event.meta.get("tool_name") == "exec_command"

    if event.kind == "tool_call" and is_command:
        body_html = render_command_body(event)
    elif event.kind in {"tool_call", "tool_output"}:
        body_html = f"<pre><code>{html.escape(event.text)}</code></pre>"
    else:
        body_html = markdown.markdown(event.text, extensions=_markdown_extensions)

    # Render attached images (data URIs) as inline <img> tags
    images = event.meta.get("images", [])
    if images:
        img_parts = []
        for url in images:
            escaped_url = html.escape(url)
            img_parts.append(
                f'<img src="{escaped_url}" class="event-image" alt="Attached image" loading="lazy">'
            )
        body_html = "".join(img_parts) + body_html

    return {
        "css_class": css_class,
        "title": event.title,
        "subtitle": None if event.meta.get("is_file_change") else event.meta.get("subtitle"),
        "timestamp": format_event_timestamp(event.timestamp),
        "body_html": body_html,
        "open_by_default": (
            event.title != "Developer instructions"
            and event.kind not in {"tool_call", "tool_output"}
        ),
    }


def render_command_body(event: Event) -> str:
    meta_items: list[str] = []
    shell = event.meta.get("shell")
    workdir = event.meta.get("workdir")
    if shell:
        meta_items.append(
            f'<span class="tool-meta-item"><strong>Shell</strong>{html.escape(str(shell))}</span>'
        )
    if workdir:
        meta_items.append(
            f'<span class="tool-meta-item"><strong>CWD</strong>{html.escape(str(workdir))}</span>'
        )

    parts: list[str] = []
    if meta_items:
        parts.append(f'<div class="tool-meta-row">{"".join(meta_items)}</div>')

    output_text = event.meta.get("output_text", "").strip()
    if output_text:
        parts.append('<div class="event-section-label">Output</div>')
        parts.append(f"<pre><code>{html.escape(output_text)}</code></pre>")
    else:
        parts.append("<p class=\"subtle\">No command output recorded.</p>")
    return "".join(parts)


def pagination_items(current_page: int, total_pages: int) -> list[dict[str, Any]]:
    return [
        {
            "page_number": page_number,
            "href": f"page-{page_number:03d}.html",
            "current": page_number == current_page,
        }
        for page_number in range(1, total_pages + 1)
    ]


def parse_iso_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def format_event_timestamp(value: str | None) -> str | None:
    parsed = parse_iso_datetime(value)
    if not parsed:
        return value
    return parsed.astimezone().strftime("%-I:%M:%S %p")


def format_elapsed(seconds: float) -> str:
    if seconds <= 0:
        return "0s"
    if seconds < 0.1:
        return "<0.1s"
    if seconds < 60:
        return f"{seconds:.1f}s"
    rounded = int(round(seconds))
    hours, remainder = divmod(rounded, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    return f"{minutes}m {secs}s"
