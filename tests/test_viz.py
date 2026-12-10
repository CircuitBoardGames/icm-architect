"""viz.py embeds the workspace name and data in a <script> that no heading can close or rewrite.

Ticket CircuitBoardGames/icm-architect#16: only the __DATA__ slot had "</" escaped, so a top-level
heading of "</script><script>..." closed the bundle's script block in viz.html and ran its own script on
open. And __DATA__ was substituted after __NAME__, so a heading holding that token got the raw bundle."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

VIZ = Path(__file__).resolve().parents[1] / "scripts" / "viz.py"


def _render(tmp_path, heading, body="body", title="A"):
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "AGENTS.md").write_text(f"# {heading}\n", encoding="utf-8")
    (ws / "a.md").write_text(f"# A\n\n{body}\n", encoding="utf-8")
    graph = ws / "graph.jsonl"
    lines = [{"root": "."}, {"node": "a.md", "title": title, "type": "note", "description": "", "tags": ""}]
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


def _script_block(html):
    """From BUNDLE_NAME to the first </script after it: the block the browser executes."""
    start = html.index("window.BUNDLE_NAME = ")
    return html[start:html.index("</script", start)]


def _assert_note_payload_stays_inside_the_bundle(tmp_path, payload):
    block = _script_block(_render(tmp_path, "W", body=payload, title=payload))
    assert block.rstrip().endswith(";"), "the bundle's script block was closed before its end"
    assert "<!--" not in block and "<script" not in block, block
    data = json.loads(block[block.index("window.BUNDLE = ") + len("window.BUNDLE = "):].rstrip().rstrip(";"))
    assert payload in json.dumps(data, ensure_ascii=False)
    assert json.loads(block[len("window.BUNDLE_NAME = "):block.index(";\nwindow.BUNDLE = ")]) == "W"


@pytest.mark.parametrize("payload", ["</script><script>window.PWNED = 1</script>", "<!--<script>"])
def test_a_note_body_or_title_cannot_close_or_derail_the_bundle_script_block(tmp_path, payload):
    _assert_note_payload_stays_inside_the_bundle(tmp_path, payload)


def test_a_note_body_holding_the_name_token_stays_a_plain_string__control(tmp_path):
    """PASSES ON BASE: __DATA__ was always filled after __NAME__, so a token in a note was never rewritten."""
    _assert_note_payload_stays_inside_the_bundle(tmp_path, "__NAME__")


def test_a_heading_cannot_open_an_html_comment_in_the_script_block(tmp_path):
    html = _render(tmp_path, "<!--<script>")
    assert "<!--" not in _script_block(html)
    assert _bundle_name(html) == "<!--<script>"


SCHEME = __import__("re").compile(r"^[a-z][a-z0-9+.-]*:", __import__("re").I)  # what a browser reads as a scheme


def _resources(tmp_path, names):
    """Render a workspace holding one note per name; return {name: the Resource link's target}."""
    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "AGENTS.md").write_text("# W\n", encoding="utf-8")
    lines = [{"root": "."}]
    for name in names:
        (ws / name).write_text("# T\n\nbody\n", encoding="utf-8")
        lines.append({"node": name, "title": name, "type": "note", "description": "", "tags": ""})
    graph = ws / "graph.jsonl"
    graph.write_text("".join(json.dumps(x) + "\n" for x in lines), encoding="utf-8")
    subprocess.run([sys.executable, "-I", str(VIZ), str(graph)], check=True, capture_output=True, timeout=60)
    html = (ws / "viz.html").read_text(encoding="utf-8")
    start = html.index("window.BUNDLE = ") + len("window.BUNDLE = ")
    bundle, _ = json.JSONDecoder().raw_decode(html[start:])
    found = {}

    def walk(x):
        if isinstance(x, dict):
            if "resource" in x and "label" in x:
                found[x["label"]] = x["resource"]
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(bundle)
    return found, html


@pytest.mark.parametrize("name", ["javascript:alert(document.domain).md", "data:text.md", "vbscript:x.md", "JaVaScRiPt:x.md"])
def test_a_file_named_like_a_scheme_is_linked_as_a_path(tmp_path, name):
    """deepsec #18: the Resource link's href was the bare name, so a click ran `javascript:`."""
    found, _ = _resources(tmp_path, [name])
    assert found[name] == "./" + name and not SCHEME.match(found[name])


def test_the_page_does_not_trust_the_data_for_that_either(tmp_path):
    """The sink has its own guard: the href is never the data's text as it came. Read, not run: no
    browser here, so this holds the line's presence and not what a browser does with it."""
    _, html = _resources(tmp_path, ["a.md"])
    assert "a.href = data.resource;" not in html
    assert 'a.href = /^[a-z][a-z0-9+.-]*:/i.test(data.resource) ? "./" + data.resource : data.resource;' in html


def test_an_ordinary_note_still_links_to_its_file__control(tmp_path):
    found, _ = _resources(tmp_path, ["a.md"])
    assert list(found) == ["a.md"]
    assert (tmp_path / "ws" / found["a.md"]).is_file(), "with or without the ./, it names the note's file"

