from __future__ import annotations

import tempfile
import webbrowser
from pathlib import Path

import click
from click_default_group import DefaultGroup
import questionary

from .gist import GistError, publish_directory_to_gist
from .parser import (
    collect_sessions,
    find_session_path,
    load_session,
    load_session_index,
    resolve_session_title,
    session_id_from_path,
    slugify,
)
from .render import render_archive, render_session


DEFAULT_SESSION_SOURCES = [
    Path("~/.codex/sessions").expanduser(),
    Path("~/.codex/archived_sessions").expanduser(),
]
DEFAULT_INDEX_PATH = Path("~/.codex/session_index.jsonl").expanduser()


def _common_output_options(function):
    function = click.option("-o", "--output", type=click.Path(path_type=Path))(function)
    function = click.option(
        "-a",
        "--output-auto",
        is_flag=True,
        help="Create a subdirectory named after the session.",
    )(function)
    function = click.option(
        "--open/--no-open",
        "open_browser",
        default=None,
        help="Open the generated index page in a browser.",
    )(function)
    function = click.option(
        "--gist/--no-gist",
        "publish_gist",
        default=False,
        help="Upload generated files to a private GitHub Gist using gh.",
    )(function)
    return function


def _session_sources(
    source: Path | None, archived_source: Path | None
) -> list[Path]:
    return [
        (source or DEFAULT_SESSION_SOURCES[0]).expanduser(),
        (archived_source or DEFAULT_SESSION_SOURCES[1]).expanduser(),
    ]


def resolve_output_dir(
    output: Path | None,
    output_auto: bool,
    open_browser: bool | None,
    session_title: str,
    session_id: str,
) -> tuple[Path, bool]:
    should_open = open_browser if open_browser is not None else output is None
    base_dir = output
    if base_dir is None:
        base_dir = Path(tempfile.mkdtemp(prefix="codex-transcript-"))
        output_auto = False
    if output_auto:
        name = f"{slugify(session_title)}-{session_id[:8]}"
        base_dir = base_dir / name
    return base_dir, should_open


def maybe_publish_gist(
    publish_gist: bool,
    output_dir: Path,
    transcript_title: str,
    session_id: str,
) -> None:
    if not publish_gist:
        return
    description = f"codex-transcripts: {transcript_title} ({session_id[:8]})"
    try:
        result = publish_directory_to_gist(output_dir, description, public=False)
    except GistError as ex:
        raise click.ClickException(f"Failed to create gist: {ex}") from ex
    click.echo(f"Gist: {result.gist_url}")
    click.echo(f"Preview: {result.preview_url}")


@click.group(cls=DefaultGroup, default="local", default_if_no_args=True)
def main() -> None:
    """Convert local Codex session transcripts into HTML."""


@main.command()
@click.argument("selector", required=False)
@click.option("--source", type=click.Path(path_type=Path))
@click.option("--archived-source", type=click.Path(path_type=Path))
@click.option(
    "--index-file",
    type=click.Path(path_type=Path),
    default=DEFAULT_INDEX_PATH,
    show_default=True,
)
@click.option("--limit", type=int, default=20, show_default=True)
@_common_output_options
def local(
    selector: str | None,
    source: Path | None,
    archived_source: Path | None,
    index_file: Path,
    limit: int,
    output: Path | None,
    output_auto: bool,
    open_browser: bool | None,
    publish_gist: bool,
) -> None:
    """Pick or resolve a local session and render it."""

    sources = _session_sources(source, archived_source)
    index_map = load_session_index(index_file.expanduser())

    if selector:
        session_path = find_session_path(selector, sources, index_map)
    else:
        options = collect_sessions(sources, index_map, limit=limit)
        if not options:
            raise click.ClickException("No local sessions found.")
        choice = questionary.select(
            "Choose a Codex session",
            choices=[
                questionary.Choice(
                    title=(
                        f"{item.title}  [{item.session_id[:8]}]  "
                        f"{item.updated_at or item.started_at or 'unknown'}"
                    ),
                    value=str(item.path),
                    description=item.summary,
                )
                for item in options
            ],
        ).ask()
        if not choice:
            raise click.ClickException("No session selected.")
        session_path = Path(choice)

    transcript = load_session(session_path)
    transcript.title = resolve_session_title(session_path, index_map, transcript)
    output_dir, should_open = resolve_output_dir(
        output, output_auto, open_browser, transcript.title, transcript.session_id
    )
    index_html = render_session(transcript, output_dir)
    click.echo(f"Rendered: {index_html}")
    maybe_publish_gist(
        publish_gist, output_dir, transcript.title, transcript.session_id
    )
    if should_open:
        webbrowser.open(index_html.as_uri())


@main.command()
@click.argument("session_file", type=click.Path(exists=True, path_type=Path))
@_common_output_options
def json(
    session_file: Path,
    output: Path | None,
    output_auto: bool,
    open_browser: bool | None,
    publish_gist: bool,
) -> None:
    """Render a specific Codex JSONL transcript file."""

    transcript = load_session(session_file)
    output_dir, should_open = resolve_output_dir(
        output, output_auto, open_browser, transcript.title, transcript.session_id
    )
    index_html = render_session(transcript, output_dir)
    click.echo(f"Rendered: {index_html}")
    maybe_publish_gist(
        publish_gist, output_dir, transcript.title, transcript.session_id
    )
    if should_open:
        webbrowser.open(index_html.as_uri())


@main.command()
@click.option("--source", type=click.Path(path_type=Path))
@click.option("--archived-source", type=click.Path(path_type=Path))
@click.option(
    "--index-file",
    type=click.Path(path_type=Path),
    default=DEFAULT_INDEX_PATH,
    show_default=True,
)
@click.option(
    "-o",
    "--output",
    type=click.Path(path_type=Path),
    default=Path("./codex-archive"),
    show_default=True,
)
@click.option(
    "--open/--no-open",
    "open_browser",
    default=False,
    help="Open the generated archive in a browser.",
)
def all(
    source: Path | None,
    archived_source: Path | None,
    index_file: Path,
    output: Path,
    open_browser: bool,
) -> None:
    """Build an archive for all discovered sessions."""

    output = output.expanduser()
    output.mkdir(parents=True, exist_ok=True)
    sources = _session_sources(source, archived_source)
    index_map = load_session_index(index_file.expanduser())
    sessions = collect_sessions(sources, index_map)
    if not sessions:
        raise click.ClickException("No local sessions found.")

    for item in sessions:
        transcript = load_session(item.path)
        transcript.title = resolve_session_title(item.path, index_map, transcript)
        session_dir = output / f"{slugify(transcript.title)}-{item.session_id[:8]}"
        render_session(transcript, session_dir)

    render_archive(sessions, output)
    archive_index = output / "index.html"
    click.echo(f"Archive: {archive_index}")
    if open_browser:
        webbrowser.open(archive_index.as_uri())


if __name__ == "__main__":
    main()
