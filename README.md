# codex-transcripts

Convert local Codex / T3 Code JSONL session transcripts into readable multi-page HTML.

This is a first working cut modeled on the workflow Simon Willison described for `claude-code-transcripts`, but adapted to Codex's local session format in `~/.codex/sessions`.

## Installation

Run it from this repo without installing globally:

```bash
uv run codex-transcripts --help
```

If you want uv's isolated tool mode against this local checkout, use:

```bash
uv tool run --from . codex-transcripts --help
```

Or install it as a tool:

```bash
uv tool install .
```

Do not use bare `uvx codex-transcripts` for this repo. That currently resolves to a different package with the same command name.

## Usage

The CLI currently supports three commands:

- `local` (default): pick or resolve a local session from `~/.codex/sessions`
- `json`: convert a specific `.jsonl` session file
- `all`: build an archive for all discovered local sessions

Quick start:

```bash
uv run codex-transcripts
```

That opens an interactive picker of recent sessions, writes HTML to a temporary directory, and opens `index.html` in your browser.

Convert a specific session by id or file path:

```bash
uv run codex-transcripts local SESSION_ID -o ./out
uv run codex-transcripts json ~/.codex/sessions/YYYY/MM/DD/rollout-...jsonl -o ./out
```

Publish a rendered session to a private gist using the authenticated `gh` account:

```bash
uv run codex-transcripts local --gist
uv run codex-transcripts json ~/.codex/sessions/YYYY/MM/DD/rollout-...jsonl -o ./out --gist
```

When `--gist` is used, the CLI prints both the private Gist URL and a `gisthost.github.io` preview URL for sharing.

Build an archive:

```bash
uv run codex-transcripts all -o ./codex-archive
```

## What It Renders

The renderer currently understands:

- real user prompts
- assistant commentary and final responses
- reasoning summaries
- tool calls and tool outputs
- turn aborts
- session metadata and latest token usage totals

It intentionally ignores duplicated `event_msg` entries for user/assistant text because those are already present in the `response_item` stream.

## Notes

- Sources default to both `~/.codex/sessions` and `~/.codex/archived_sessions`
- Session titles are taken from `~/.codex/session_index.jsonl` when available
- The tool can publish rendered session files to a private GitHub Gist via `gh`
- It does not yet fetch remote/web transcripts

## Development

```bash
uv run pytest
uv run codex-transcripts --help
```
