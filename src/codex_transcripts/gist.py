from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path


class GistError(RuntimeError):
    """Raised when gist creation fails."""


GIST_URL_RE = re.compile(r"github\.com/[^/]+/([0-9a-fA-F]+)")
GIST_PREVIEW_MARKER = "data-codex-gist-preview"
GIST_PREVIEW_SCRIPT = f"""
<script {GIST_PREVIEW_MARKER}="true">
(function() {{
  var hostname = window.location.hostname;
  if (hostname !== "gisthost.github.io" && hostname !== "gistpreview.github.io") return;
  var match = window.location.search.match(/^\\?([^/]+)/);
  if (!match) return;
  var gistId = match[1];

  function rewriteLinks(root) {{
    (root || document).querySelectorAll("a[href]").forEach(function(link) {{
      var href = link.getAttribute("href");
      if (!href) return;
      if (href.startsWith("?")) return;
      if (
        href.startsWith("http://") ||
        href.startsWith("https://") ||
        href.startsWith("//") ||
        href.startsWith("#") ||
        href.startsWith("mailto:") ||
        href.startsWith("javascript:")
      ) return;
      var parts = href.split("#");
      var filename = parts[0];
      var anchor = parts.length > 1 ? "#" + parts[1] : "";
      link.setAttribute("href", "?" + gistId + "/" + filename + anchor);
    }});
  }}

  rewriteLinks();
  if (document.readyState === "loading") {{
    document.addEventListener("DOMContentLoaded", function() {{ rewriteLinks(); }});
  }}

  var observer = new MutationObserver(function(mutations) {{
    mutations.forEach(function(mutation) {{
      mutation.addedNodes.forEach(function(node) {{
        if (node.nodeType === 1) {{
          rewriteLinks(node);
        }}
      }});
    }});
  }});

  function startObserving() {{
    if (document.body) {{
      observer.observe(document.body, {{ childList: true, subtree: true }});
    }} else {{
      setTimeout(startObserving, 10);
    }}
  }}
  startObserving();
}})();
</script>
"""


@dataclass(frozen=True)
class GistPublishResult:
    gist_url: str
    gist_id: str
    preview_url: str


def publish_directory_to_gist(
    directory: Path,
    description: str,
    *,
    public: bool = False,
) -> GistPublishResult:
    directory = directory.expanduser().resolve()
    files = sorted(path for path in directory.iterdir() if path.is_file())
    if not files:
        raise GistError(f"No files found to publish in {directory}")

    inject_gisthost_preview_js(directory)

    cmd = ["gh", "gist", "create"]
    if public:
        cmd.append("--public")
    cmd.extend(["-d", description, *map(str, files)])
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        stderr = result.stderr.strip() or result.stdout.strip() or "unknown gh error"
        raise GistError(stderr)
    gist_url = result.stdout.strip().splitlines()[-1]
    gist_id = gist_id_from_url(gist_url)
    if not gist_id:
        raise GistError(f"Could not determine gist id from URL: {gist_url}")
    return GistPublishResult(
        gist_url=gist_url,
        gist_id=gist_id,
        preview_url=gisthost_preview_url(gist_id),
    )


def gist_id_from_url(gist_url: str) -> str | None:
    match = GIST_URL_RE.search(gist_url.strip())
    if not match:
        return None
    return match.group(1)


def gisthost_preview_url(gist_id: str, file_name: str = "index.html") -> str:
    return f"https://gisthost.github.io/?{gist_id}/{file_name}"


def inject_gisthost_preview_js(directory: Path) -> None:
    for file_path in sorted(directory.iterdir()):
        if file_path.suffix.lower() != ".html" or not file_path.is_file():
            continue
        contents = file_path.read_text(encoding="utf-8")
        updated = inject_gisthost_preview_js_into_html(contents)
        if updated != contents:
            file_path.write_text(updated, encoding="utf-8")


def inject_gisthost_preview_js_into_html(contents: str) -> str:
    if GIST_PREVIEW_MARKER in contents:
        return contents
    if "</body>" in contents:
        return contents.replace("</body>", f"{GIST_PREVIEW_SCRIPT}\n  </body>", 1)
    return f"{contents}\n{GIST_PREVIEW_SCRIPT}\n"
