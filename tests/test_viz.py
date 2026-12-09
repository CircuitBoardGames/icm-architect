"""viz.py embeds the workspace name and data in a <script> that no heading can close or rewrite.

Ticket CircuitBoardGames/icm-architect#16: only the __DATA__ slot had "</" escaped, so a top-level
heading of "</script><script>..." closed the bundle's script block in viz.html and ran its own script on
open. And __DATA__ was substituted after __NAME__, so a heading holding that token got the raw bundle."""
import json
import subprocess
import sys
from pathlib import Path

VIZ = Path(__file__).resolve().parents[1] / "scripts" / "viz.py"


def _render(tmp_path, heading):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "AGENTS.md").write_text(f"# {heading}\n", encoding="utf-8")
    (ws / "a.md").write_text("# A\n\nbody\n", encoding="utf-8")
    graph = ws / "graph.jsonl"
    lines = [{"root": "."}, {"node": "a.md", "title": "A", "type": "note", "description": "", "tags": ""}]
    graph.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    subprocess.run([sys.executable, "-I", str(VIZ), str(graph)], check=True, capture_output=True, timeout=60)
    return (ws / "viz.html").read_text(encoding="utf-8")


def _bundle_name(html):
    """The JS value assigned to BUNDLE_NAME, read inside the script block the browser would see."""
    start = html.index("window.BUNDLE_NAME = ")
    block = html[start:html.index("</script", start)]
    assert "window.BUNDLE = " in block, "the bundle's script block was closed before the bundle"
    return json.loads(block[len("window.BUNDLE_NAME = "):block.index(";\nwindow.BUNDLE = ")])


def test_a_heading_cannot_close_the_bundle_script_block(tmp_path):
    heading = "</script><script>window.PWNED = 1</script>"
    assert _bundle_name(_render(tmp_path, heading)) == heading


def test_a_heading_holding_the_data_token_stays_a_plain_string(tmp_path):
    heading = "notes __DATA__ here"
    assert _bundle_name(_render(tmp_path, heading)) == heading


def test_a_plain_heading_is_the_bundle_name__control(tmp_path):
    """PASSES ON BASE: an ordinary heading was always embedded correctly."""
    assert _bundle_name(_render(tmp_path, "My Workspace")) == "My Workspace"
