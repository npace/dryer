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


def test_renamed_locals_literals_and_node_paths_match(tmp_path):
    write_source(tmp_path, "left.gd", GD_LEFT)
    write_source(tmp_path, "right.gd", GD_RIGHT)
    assert scores(tmp_path, threshold=0.99) == [("gdscript", "left.gd", "right.gd", 1.0)]


def test_every_node_path_form_is_one_marker(tmp_path):
    left = 'func alpha():\n\tuse($A/B/C, ^"x/y", &"x")\n'
    right = 'func beta():\n\tuse(%U, 5, "s")\n'
    assert score_of(tmp_path, left, right) == 1.0


def test_a_different_called_name_lowers_the_score(tmp_path):
    right = GD_RIGHT.replace("filter(", "select(")
    assert score_of(tmp_path, GD_LEFT, right) < 1.0


def test_a_different_method_name_lowers_the_score(tmp_path):
    left = "func alpha(n):\n\tn.emit(1)\n"
    right = "func beta(m):\n\tm.connect(2)\n"
    assert score_of(tmp_path, left, right) < 1.0


def test_a_chained_call_keeps_each_method_name(tmp_path):
    left = "func alpha():\n\tget_tree().create_timer(1.0).start()\n"
    right = "func beta():\n\tget_tree().create_tween(2.0).start()\n"
    assert score_of(tmp_path, left, right) < 1.0


def test_is_and_as_are_different_operators(tmp_path):
    left = "func alpha(n):\n\treturn n is Node\n"
    right = "func beta(m):\n\treturn m as Node\n"
    assert score_of(tmp_path, left, right) < 1.0


def test_in_and_is_are_different_operators(tmp_path):
    left = "func alpha(n, xs):\n\treturn n in xs\n"
    right = "func beta(m, ys):\n\treturn m is ys\n"
    assert score_of(tmp_path, left, right) < 1.0


def test_lambdas_and_nested_functions_are_not_separate_forms():
    source = """\
func alpha(xs):
	var f = func(x): return x * 2
	var g = func named(y): return y
	func inner(z):
		return z
	return f.call(xs)
"""
    assert spans(source) == [(1, 6)]


def test_functions_constructors_and_inner_class_methods_are_forms():
    source = """\
extends Node
signal hit(amount)
const SPEED = 3.0
@export var health: int = 10
@onready var sprite = $Sprite

func _init():
	health = 5

static func make():
	return new()

class Inner:
	func go(x):
		return x + 1
	static func other():
		pass
"""
    assert spans(source) == [(7, 8), (10, 11), (14, 15), (16, 17)]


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


def test_a_function_inside_a_class_level_lambda_is_not_a_form():
    source = """\
var f = func():
	func inner(y):
		return y
	return 1
"""
    assert spans(source) == []


def fingerprints_of(body: str) -> set[str]:
    entries, warning = entries_in_source("gdscript", f"func alpha(n, xs):\n\t{body}\n", "a.gd", "a.gd")
    assert warning is None
    return entries[0].fingerprints


def test_each_keyword_operator_stays_in_the_structure():
    for keyword in ["in", "is", "as"]:
        assert f'"{keyword}"' in fingerprints_of(f"return n {keyword} xs"), keyword


def test_the_in_of_a_for_loop_is_syntax():
    assert '"in"' not in fingerprints_of("for i in xs:\n\t\tuse(i)")
