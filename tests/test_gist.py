from pathlib import Path

import pytest

from codex_transcripts.gist import (
    GistError,
    gisthost_preview_url,
    inject_gisthost_preview_js_into_html,
    publish_directory_to_gist,
)


def test_publish_directory_to_gist_invokes_gh(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "index.html").write_text(
        '<html><a href="page-001.html">next</a></html>', encoding="utf-8"
    )
    (tmp_path / "page-001.html").write_text(
        '<html><a href="index.html">back</a></html>', encoding="utf-8"
    )

    captured: list[list[str]] = []

    class Result:
        def __init__(self, returncode: int, stdout: str = "", stderr: str = "") -> None:
            self.returncode = returncode
            self.stdout = stdout
            self.stderr = stderr

    def fake_run(cmd: list[str], capture_output: bool, text: bool) -> Result:
        captured.append(cmd)
        if cmd[:3] == ["gh", "gist", "create"]:
            return Result(0, "https://gist.github.com/example-user/abc123\n")
        return Result(0, "updated\n")

    monkeypatch.setattr("codex_transcripts.gist.subprocess.run", fake_run)

    result = publish_directory_to_gist(tmp_path, "example")
    assert result.gist_url == "https://gist.github.com/example-user/abc123"
    assert result.preview_url == gisthost_preview_url("abc123")
    assert captured[0] == [
        "gh",
        "gist",
        "create",
        "-d",
        "example",
        str(tmp_path / "index.html"),
        str(tmp_path / "page-001.html"),
    ]
    assert len(captured) == 1
    assert 'data-codex-gist-preview="true"' in (tmp_path / "index.html").read_text(
        encoding="utf-8"
    )
    assert 'data-codex-gist-preview="true"' in (
        tmp_path / "page-001.html"
    ).read_text(encoding="utf-8")


def test_publish_directory_to_gist_raises_on_gh_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    (tmp_path / "index.html").write_text("<html></html>", encoding="utf-8")

    class Result:
        returncode = 1
        stdout = ""
        stderr = "boom"

    monkeypatch.setattr(
        "codex_transcripts.gist.subprocess.run",
        lambda *args, **kwargs: Result(),
    )

    with pytest.raises(GistError, match="boom"):
        publish_directory_to_gist(tmp_path, "example")


def test_inject_gisthost_preview_js_into_html_is_idempotent() -> None:
    html = """
    <a href="index.html">Home</a>
    <a href="page-001.html">Page</a>
    </body>
    """
    injected = inject_gisthost_preview_js_into_html(html)
    assert 'data-codex-gist-preview="true"' in injected
    assert 'gisthost.github.io' in injected
    assert injected.count('data-codex-gist-preview="true"') == 1
    reinjected = inject_gisthost_preview_js_into_html(injected)
    assert reinjected == injected
