from pathlib import Path

from dryer.discover import iter_source_files, language_of
from dryer.extract import entries_in_source
from dryer.scan import find_duplicates, scan_files


def write_source(root: Path, name: str, text: str) -> None:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def scores(root: Path, threshold: float = 0.0):
    files = sorted(path for path in root.rglob("*.gd") if path.is_file())
    entries, warnings = scan_files(files, root, min_lines=1, min_nodes=1)
    assert warnings == []
    found = find_duplicates(entries, threshold=threshold)
    return [(item.language, item.left.file, item.right.file, item.score) for item in found]


def spans(source: str) -> list[tuple[int, int]]:
    entries, warning = entries_in_source("gdscript", source, "a.gd", "a.gd")
    assert warning is None
    return [(entry.start_line, entry.end_line) for entry in entries]


def score_of(tmp_path: Path, left: str, right: str) -> float:
    write_source(tmp_path, "left.gd", left)
    write_source(tmp_path, "right.gd", right)
    found = scores(tmp_path)
    assert len(found) == 1
    return found[0][3]


GD_LEFT = """\
extends Node

func alpha(xs):
	var ys = filter(xs, 3)
	$Sprite/Anim.visible = true
	hit.emit("ouch")
	return map(ys, inc)
"""

GD_RIGHT = """\
extends Node

func beta(items):
	var kept = filter(items, "four")
	%Unique.visible = false
	damaged.emit(12)
	return map(kept, dec)
"""


def test_gd_files_are_gdscript():
    assert language_of("player.gd") == "gdscript"


def test_test_scripts_addons_and_editor_cache_are_skipped(tmp_path):
    for name in [
        "player.gd",
        "test_player.gd",
        "tests/helper.gd",
        "test/helper.gd",
        "addons/gut/gut.gd",
        ".godot/editor/cache.gd",
    ]:
        write_source(tmp_path, name, "func a():\n\tpass\n")
    found = [path.relative_to(tmp_path.resolve()).as_posix() for path in iter_source_files([tmp_path])]
    assert found == ["player.gd"]
