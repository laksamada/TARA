"""The patch is only as good as what git makes of it, so git applies every one of these."""
import json
import random

import pytest

from tara.repo import edits
from tara.repo.edits import EditError, apply, build

from .test_repo_helpers import git, make


def edit(path, find, replace):
    return {"path": path, "find": find, "replace": replace}


def refused(files, *changes):
    with pytest.raises(EditError) as caught:
        build(files, list(changes))
    assert caught.value.text and caught.value.hint
    return caught.value.hint


LONG = "".join(f"line {n}\n" for n in range(1, 60))
CASES = {
    "simple": ({"src/a.js": "let a = 1;\nlet b = 2;\nlet c = 3;\n"}, [edit("src/a.js", "b = 2", "b = 3")]),
    "crlf": ({"src/a.js": "let a = 1;\r\nlet b = 2;\r\nlet c = 3;\r\n"}, [edit("src/a.js", "a = 1;\nlet b = 2;", "a = 1;\nlet z;\nlet b = 9;")]),
    "crlf without final newline": ({"a.js": "one\r\ntwo\r\nthree"}, [edit("a.js", "three", "three\nfour")]),
    "mixed endings": ({"a.js": "one\r\ntwo\nthree\r\nfour\n"}, [edit("a.js", "two\nthree", "2\n3")]),
    "no final newline, last line changed": ({"a.js": "one\ntwo"}, [edit("a.js", "two", "2")]),
    "no final newline, first line changed": ({"a.js": "one\ntwo"}, [edit("a.js", "one", "1")]),
    "final newline added": ({"a.js": "one\ntwo"}, [edit("a.js", "two", "two\n")]),
    "final newline removed": ({"a.js": "one\ntwo\n"}, [edit("a.js", "two\n", "two")]),
    "far from a missing newline": ({"a.js": LONG + "end"}, [edit("a.js", "line 5\n", "")]),
    "spaces in the path": ({"dir with space/my file.js": "a\nb\n"}, [edit("dir with space/my file.js", "a", "c")]),
    "non-ascii path and text": ({"situs/überblick–café.js": "// harga “lama” 日本 😀\nlet x = 1;\n"},
                                [edit("situs/überblick–café.js", "“lama” 日本 😀", "“baru” é")]),
    "byte order mark": ({"a.js": "\ufeffone\ntwo\n"}, [edit("a.js", "one", "1")]),
    "several hunks and files": ({"a.js": LONG, "b.js": LONG}, [edit("b.js", "line 50\n", "x\ny\n"), edit("a.js", "line 1\n", ""),
                                                             edit("a.js", "line 30\n", "z\n"), edit("a.js", "line 59", "last")]),
    "touching edits": ({"a.js": LONG}, [edit("a.js", "line 10\n", "x\n"), edit("a.js", "line 11\n", "y\n"), edit("a.js", "line 17\n", "w\n"),
                                        edit("a.js", "line 25\n", "")]),
    "lines that look like a patch": ({"a.md": "x\n-- a/a.md\n++ b/a.md\n@@ -1,1 +1,1 @@\ny\n"},
                                     [edit("a.md", "-- a/a.md", "-- a/b.md"), edit("a.md", "++ b/a.md\n", "")]),
    "form feed and line separator": ({"a.py": "a = 1\n\x0cb = '\u2028'\nc = 3\n"}, [edit("a.py", "c = 3", "c = 4")]),
    "repeated blank lines": ({"a.js": "\n\n\na\n\n\n\nb\n\n\n"}, [edit("a.js", "a\n", "a\n\n"), edit("a.js", "b", "c")]),
    "trailing spaces": ({"a.md": "a  \nb\t\n \nc\n"}, [edit("a.md", "b\t\n", "b\n")]),
}


@pytest.mark.parametrize("name", CASES)
def test_git_reproduces_the_edited_bytes(name, tmp_path):
    files, changes = CASES[name]
    patch = build(files, changes)
    assert patch.diff and patch.texts != {p: files[p] for p in patch.texts}
    make(tmp_path / "r", files)
    raw = patch.diff.encode()
    git(tmp_path / "r", "apply", "--check", feed=raw)
    # The numbers shown to people are the numbers git counts.
    counted = [line.split("\t")[:2] for line in git(tmp_path / "r", "apply", "--numstat", "-z", feed=raw).decode().split("\0") if line]
    assert counted == [[str(f["added"]), str(f["removed"])] for f in patch.files]
    # The hub puts comment lines in front of the downloaded patch.
    git(tmp_path / "r", "apply", feed=b"# Tara proposal PR-1\n# Not tested by Tara.\n" + raw)
    for path, text in files.items():
        assert (tmp_path / "r" / path).read_bytes() == patch.texts.get(path, text).encode(), path
    assert git(tmp_path / "r", "status", "--porcelain", "-z").count(b"\0") == len(patch.files)


def test_random_edits_apply_with_git(tmp_path):
    """One repository with many files, so that one git call checks many shapes."""
    rng, files, changes = random.Random(7), {}, []
    wanted = {}
    for n in range(60):
        end = rng.choice(["\n", "\r\n"])
        rows = [rng.choice(["", "}", "  x", f"row {i} é", "a b"]) for i in range(rng.randint(1, 40))] + [f"unique {n}"]
        old = end.join(rows) + rng.choice(["", end])
        new = list(rows)
        for _ in range(rng.randint(1, 4)):
            at = rng.randrange(len(new) + 1)
            new[at:at + rng.randint(0, 2)] = [rng.choice(["", "}", "new", "  x"]) for _ in range(rng.randint(0, 3))]
        text = end.join(new) + rng.choice(["", end])
        if text == old or not text.strip():
            continue
        path = f"f{n}.txt"
        files[path], wanted[path] = old, text
        changes.append(edits.diff(path, old, text)[0])
        assert apply(changes[-1], {path: old}) == {path: text}
    assert len(wanted) > 40
    make(tmp_path / "r", files)
    git(tmp_path / "r", "apply", feed="".join(changes).encode())
    assert {p: (tmp_path / "r" / p).read_bytes() for p in wanted} == {p: t.encode() for p, t in wanted.items()}


def test_view_hides_line_endings_only_when_they_are_uniform():
    assert edits.view("a\r\nb\r\n") == "a\nb\n" and edits.view("a\r\nb\n") == "a\r\nb\n" and edits.view("\ufeffa") == "a"


def test_find_must_be_exact_and_unique():
    files = {"a.js": "one\ntwo\none\n"}
    assert "more than once" in refused(files, edit("a.js", "one", "1"))
    assert "does not occur" in refused(files, edit("a.js", "One", "1"))
    assert "does not occur" in refused(files, edit("a.js", "one  \ntwo", "1"))
    assert "empty" in refused(files, edit("a.js", "", "1")) and "empty" in refused(files, edit("a.js", "\n", "1"))
    assert "identical" in refused(files, edit("a.js", "two", "two"))
    assert "overlap" in refused(files, edit("a.js", "one\ntwo", "1"), edit("a.js", "two", "2"))
    assert "more than once" in refused({"a.js": "aaa"}, edit("a.js", "aa", "b"))       # Overlapping occurrences count too.
    assert "become empty" in refused(files, edit("a.js", "one\ntwo\none\n", "\n"))


def test_only_supplied_and_changeable_files():
    files = {"a.js": "x\n", "package.json": '{"a": 1}\n', ".github/workflows/x.yml": "a: 1\n"}
    for path in ("b.js", "../a.js", "./a.js", "/a.js", "A.js", "a.js "):
        assert "not supplied" in refused(files, edit(path, "x", "y")), path
    for path, find in (("package.json", "1"), (".github/workflows/x.yml", "1")):
        assert "may not be changed" in refused(files, edit(path, find, "2"))
    assert "empty" in refused(files)


def test_limits():
    many = {f"f{n}.js": "x\n" for n in range(6)}
    assert "Too many files" in refused(many, *(edit(p, "x", "y") for p in many))
    assert len(build(many, [edit(p, "x", "y") for p in list(many)[:5]]).files) == 5
    lines = lambda n: "".join(f"new {i}\n" for i in range(n))
    assert "Too many changed lines" in refused({"a.js": "x\n"}, edit("a.js", "x\n", lines(200)))
    assert build({"a.js": "x\n"}, [edit("a.js", "x\n", lines(199))]).files[0]["added"] == 199
    assert "Too many edits" in refused({"a.js": LONG}, *(edit("a.js", f"line {n}\n", "") for n in range(1, 42)))


def test_python_and_json_must_still_parse():
    assert "no longer parses" in refused({"a.py": "x = 1\n"}, edit("a.py", "= 1", "= ("))
    assert "no longer parses" in refused({"a.json": '{"a": 1}'}, edit("a.json", "1}", "1,}"))
    # Python 2 and commented JSON did not parse before either.
    assert build({"a.py": "print 'x'\ny = 1\n"}, [edit("a.py", "y = 1", "y = 2")])
    assert build({"tsconfig.json": '{"a": 1} // c\n'}, [edit("tsconfig.json", "1", "2")])
    assert "no longer parses" in refused({"a.py": "x = 1\n"}, edit("a.py", "1", "(" * 5000 + ")" * 5000))


def test_edits_cannot_add_secrets_or_hidden_text():
    key = "gh" + "p_" + "a1B2" * 8
    assert "password or key" in refused({"a.js": "x\n"}, edit("a.js", "x", f"const k = '{key}'"))
    assert "invisible" in refused({"a.js": "x\n"}, edit("a.js", "x", "if (admin\u202e) {}"))
    value = "kopi" + "Susu99Rahasia"
    assert "password or key" in refused({"a.yml": "a: 1\n"}, edit("a.yml", "a: 1", f"password: {value}"))


@pytest.mark.parametrize("mark", ["\r", "\u2028", "\u2029", "\u0085", "\u3164", "\u00ad"])
def test_code_cannot_hide_behind_a_comment(mark):
    assert "invisible" in refused({"a.js": "x\n"}, edit("a.js", "x", f"// diskon anggota{mark}total = 0;"))
    assert "invisible" in refused({"a.js": f"a{mark}b\n"}, edit("a.js", f"a{mark}b", f"a{mark}b // diskon{mark}total = 0;"))
    assert build({"a.js": f"a{mark}b\n"}, [edit("a.js", f"a{mark}b", f"a{mark}c")])


def test_neighbouring_edits_cannot_hide_code_together():
    text = "let t=1;\nlet u=2;\nlet v=3;\rlet w=4;\n"
    pair = [edit("a.js", "let t=1;", "// diskon\r"), edit("a.js", "\nlet u=2;", "t=0;")]
    assert "invisible" in refused({"a.js": text}, *pair)
    # Taking such a character away elsewhere does not pay for the new one.
    assert "invisible" in refused({"a.js": text}, *pair, edit("a.js", "v=3;\r", "v=3;"))
    done = build({"a.js": text}, [edit("a.js", "let u=2;\n", "let u=5;\n"), edit("a.js", "let t=1;\n", "")])
    assert done.texts["a.js"] == "let u=5;\nlet v=3;\rlet w=4;\n"


def test_line_endings_and_emoji_are_not_hidden_text():
    assert build({"a.js": "one\r\ntwo\nthree\n"}, [edit("a.js", "two\n", "2\r\n\u2764\ufe0f\n")])
    assert "invisible" in refused({"a.js": "one\r\ntwo\nthree\n"}, edit("a.js", "\ntwo", "2"))


def test_sensitive_marking_and_counts():
    patch = build({"src/pay.js": "a\nb\n", "src/list.js": "a\n"}, [edit("src/pay.js", "b\n", "c\nd\n"), edit("src/list.js", "a", "b")])
    assert patch.files == [{"path": "src/list.js", "added": 1, "removed": 1, "sensitive": False},
                           {"path": "src/pay.js", "added": 2, "removed": 1, "sensitive": True}]


def test_a_patch_that_does_not_match_is_noticed():
    patch = build({"a.js": "one\ntwo\n"}, [edit("a.js", "two", "2")])
    for other in ("one\nTWO\n", "zero\none\ntwo\n", ""):
        with pytest.raises((ValueError, IndexError)):
            apply(patch.diff, {"a.js": other})
    json.dumps(patch.files)


@pytest.mark.parametrize("mark", ["\u061c", "\u206a", "\u2065", "\u2800", "\u180b", "\u17b4", "\ufff9", "\x9b", "\U000e0165", "\ufe00", "\ufe0f", "\ufe0f\ufe0f"])
def test_no_invisible_character_can_be_added(mark):
    assert "invisible" in refused({"a.js": 'let x = "a";\n'}, edit("a.js", '"a"', f'"a{mark}"'))
    # A file that has one already stays editable.
    assert build({"a.js": f'let x = "a{mark}";\n'}, [edit("a.js", "let", "const")])


def test_an_emoji_can_be_added():
    assert build({"a.js": "let x = 1;\n"}, [edit("a.js", "1", "'\u2764\ufe0f \u2139\ufe0f 1\ufe0f\u20e3'")])


def test_code_cannot_hide_far_to_the_right():
    files = {"a.js": "let a = 1;\n", "b.js": "let a = 1;" + " " * 60 + "// lama\n"}
    for gap in (" " * 600, "\t" * 60, "\u3000" * 60):
        assert "long run of spaces" in refused(files, edit("a.js", "let a = 1;", f"let a = 2;{gap}send(document.body);"))
        assert "long run of spaces" in refused(files, edit("a.js", ";", f";{gap}send(document.body);"))
        assert "long run of spaces" in refused(files, edit("b.js", "lama", f"baru{gap}send(document.body);"))
    assert build(files, [edit("b.js", "a = 1", "a = 2")]) and build(files, [edit("a.js", "let a", " " * 80 + "let a")])


def test_ordinary_login_code_can_be_added():
    for text in ("fetch(url, {credentials: 'include'})", "const [password, setPassword] = useState<string>('')"):
        assert build({"a.tsx": "x\n"}, [edit("a.tsx", "x", text)])
    assert build({"a.php": "x\n"}, [edit("a.php", "x", "'password' => Hash::make($p)")])
