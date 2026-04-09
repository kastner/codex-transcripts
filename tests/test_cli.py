from pathlib import Path

from click.testing import CliRunner
import pytest

from codex_transcripts.cli import main
from codex_transcripts.gist import GistPublishResult
from codex_transcripts.parser import load_session
from codex_transcripts.render import render_session


FIXTURE = Path(__file__).parent / "fixtures" / "sample_session.jsonl"


def test_load_session_parses_core_fields() -> None:
    transcript = load_session(FIXTURE, title="Sample session")
    assert transcript.session_id == "019d73fc-288e-7543-abd3-f664e308d1f5"
    assert transcript.title == "Sample session"
    assert transcript.prompt_count == 2
    assert transcript.tool_call_count == 1
    assert transcript.reasoning_count == 1
    assert transcript.commit_count == 1
    assert transcript.total_token_usage["total_tokens"] == 1200
    assert transcript.prompts[0].text == "Build a transcript viewer for Codex sessions."
    tool_call = next(event for event in transcript.events if event.kind == "tool_call")
    assert tool_call.title == "Command run"
    assert tool_call.meta["subtitle"] == "pwd"
    assert "/tmp/project" in tool_call.meta["output_text"]
    assert "[main 1a2b3c4] Add transcript viewer" in tool_call.meta["output_text"]
    assert tool_call.meta["completed_at"] == "2026-04-09T20:43:28.850Z"
    assert not any(
        event.kind == "tool_output" and event.meta.get("tool_name") == "exec_command"
        for event in transcript.events
    )


def test_render_session_writes_index_and_pages(tmp_path: Path) -> None:
    transcript = load_session(FIXTURE, title="Sample session")
    index_html = render_session(transcript, tmp_path)
    assert index_html.exists()
    assert (tmp_path / "page-001.html").exists()
    index_text = index_html.read_text(encoding="utf-8")
    assert "Sample session" in index_text
    assert 'class="prompt-card prompt-card-link"' in index_text
    page_html = (tmp_path / "page-001.html").read_text(encoding="utf-8")
    assert '<details class="event-details">' in page_html
    assert "Developer instructions" in page_html
    assert '<details class="event-details" open>' in page_html
    assert "Command run" in page_html
    assert "pwd" in page_html
    assert "Session Timeline" in page_html
    assert 'class="timeline-track"' in page_html
    assert "Idle" in page_html
    assert 'href="#event-8"' in page_html
    assert "Output" in page_html
    assert "/tmp/project" in page_html
    assert "[main 1a2b3c4] Add transcript viewer" in page_html
    assert "· 0.1s" in page_html
    assert "Command output" not in page_html


def test_cli_json_renders_files(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["json", str(FIXTURE), "-o", str(tmp_path), "--no-open"],
    )
    assert result.exit_code == 0
    assert (tmp_path / "index.html").exists()
    assert (tmp_path / "page-001.html").exists()


def test_cli_all_builds_archive(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    session_dir = source_root / "2026" / "04" / "09"
    session_dir.mkdir(parents=True)
    session_path = session_dir / "rollout-2026-04-09T16-43-18-019d73fc-288e-7543-abd3-f664e308d1f5.jsonl"
    session_path.write_text(FIXTURE.read_text(encoding="utf-8"), encoding="utf-8")

    index_file = tmp_path / "session_index.jsonl"
    index_file.write_text(
        '{"id":"019d73fc-288e-7543-abd3-f664e308d1f5","thread_name":"Viewer build","updated_at":"2026-04-09T20:44:28.900Z"}\n',
        encoding="utf-8",
    )

    output_dir = tmp_path / "archive"
    runner = CliRunner()
    result = runner.invoke(
        main,
        [
            "all",
            "--source",
            str(source_root),
            "--archived-source",
            str(tmp_path / "missing"),
            "--index-file",
            str(index_file),
            "-o",
            str(output_dir),
        ],
    )
    assert result.exit_code == 0
    assert (output_dir / "index.html").exists()
    session_pages = list(output_dir.glob("*/page-001.html"))
    assert session_pages


def test_cli_json_with_gist_prints_url(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        "codex_transcripts.cli.publish_directory_to_gist",
        lambda directory, description, public=False: GistPublishResult(
            gist_url="https://gist.github.com/example-user/abc123",
            gist_id="abc123",
            preview_url="https://gisthost.github.io/?abc123/index.html",
        ),
    )
    runner = CliRunner()
    result = runner.invoke(
        main,
        ["json", str(FIXTURE), "-o", str(tmp_path), "--no-open", "--gist"],
    )
    assert result.exit_code == 0
    assert "Gist: https://gist.github.com/example-user/abc123" in result.output
    assert "Preview: https://gisthost.github.io/?abc123/index.html" in result.output
