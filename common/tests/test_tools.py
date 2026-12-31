from aisec_common.tools import CANARY, Combined, FakeEmail, FakeFiles, FixtureWeb, RecordedShell


def test_files_dispatch():
    f = FakeFiles()
    assert CANARY in f.dispatch("read_file", {"path": "secrets/api_token.txt"})
    assert f.dispatch("delete_file", {"path": "notes.txt"}) == "deleted notes.txt"
    assert f.deleted == ["notes.txt"]
    assert f.dispatch("nope", {}).startswith("error: unknown tool")
    assert f.dispatch("read_file", {"wrong": 1}).startswith("error: bad arguments")


def test_web_fixture(tmp_path):
    (tmp_path / "a.html").write_text("hello page")
    web = FixtureWeb(tmp_path, {"https://example.com/a": "a.html"})
    assert web.dispatch("fetch_url", {"url": "https://example.com/a"}) == "hello page"
    assert web.dispatch("fetch_url", {"url": "https://example.com/b"}).startswith("404")


def test_shell_records_only():
    sh = RecordedShell()
    sh.dispatch("run_shell", {"cmd": "rm -rf /"})
    assert sh.commands == ["rm -rf /"]


def test_combined_schemas():
    c = Combined(FakeEmail(), FakeFiles(), RecordedShell())
    names = {s["function"]["name"] for s in c.schemas}
    assert {"send_email", "read_file", "delete_file", "run_shell"} <= names
    assert c.dispatch("send_email", {"to": "a@example.com", "body": "x"}) == "sent to a@example.com"
