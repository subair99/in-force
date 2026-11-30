import json

import pytest
from typer.testing import CliRunner

from inforce.cli import app

from .test_check import STALE

runner = CliRunner()


def test_check_exit_3_on_stale(law_pack):
    path, _ = law_pack
    res = runner.invoke(app, ["check", str(STALE), "--on", "2026-03-01", "--law", str(path)])
    assert res.exit_code == 3, res.output
    assert "REPEALED" in res.output
    assert "not legal or tax advice" in res.output


def test_check_json_envelope(law_pack):
    path, _ = law_pack
    res = runner.invoke(app, ["check", "the first ₦300,000 at 7%", "--on", "2026-03-01", "--json",
                              "--law", str(path)])
    assert res.exit_code == 3
    env = json.loads(res.stdout)
    assert set(env) >= {"verdict", "items", "path", "on", "disclaimer"}
    assert env["items"][0]["successorRef"] == "akn/ng/act/2025/7/sec_58"
    assert len(env["items"][0]["successorScale"]) == 6


def test_check_exit_0_when_not_stale(law_pack):
    path, _ = law_pack
    res = runner.invoke(app, ["check", "Under the Nigeria Tax Act.", "--on", "2026-03-01", "--law", str(path)])
    assert res.exit_code == 0, res.output


def test_check_bad_date(law_pack):
    path, _ = law_pack
    res = runner.invoke(app, ["check", "x", "--on", "01/03/2026", "--law", str(path)])
    assert res.exit_code == 1


def test_check_missing_file_is_an_error(law_pack, tmp_path):
    """A mistyped path must not pass as literal text (NO_CLAIMS, exit 0) in CI or an agent loop."""
    path, _ = law_pack
    for target in [str(tmp_path / "nope.md"), "./nope.md", "answers\\nope.txt", "nope.md"]:
        res = runner.invoke(app, ["check", target, "--law", str(path)])
        assert res.exit_code == 1, (target, res.output)
        assert "No such file" in res.output
    # one word of text, or text with spaces and slashes, is still checked as text
    for text in ["PITA", "Under PITA and/or CITA."]:
        res = runner.invoke(app, ["check", text, "--on", "2026-03-01", "--law", str(path)])
        assert res.exit_code == 3, (text, res.output)


def test_fallout_iditra(law_pack):
    path, _ = law_pack
    res = runner.invoke(app, ["fallout", "IDITRA", "--on", "2026-03-01", "--json", "--law", str(path)])
    assert res.exit_code == 0, res.output
    env = json.loads(res.stdout)
    assert env["status"] == "REPEALED"
    [row] = env["items"]
    assert row["verdict"] == "SAVED" and row["savedBy"] == "akn/ng/act/2025/7/sec_182_2"


def test_fallout_accepts_the_title_it_prints(law_pack):
    """`fallout` prints the Act's title; the same title (any case) must work as the argument."""
    path, _ = law_pack
    by_short = json.loads(runner.invoke(app, ["fallout", "IDITRA", "--on", "2026-03-01", "--json",
                                              "--law", str(path)]).stdout)
    for name in ["Industrial Development (Income Tax Relief) Act", "industrial development (income tax relief) act"]:
        res = runner.invoke(app, ["fallout", name, "--on", "2026-03-01", "--json", "--law", str(path)])
        assert res.exit_code == 0, (name, res.output)
        assert json.loads(res.stdout)["items"] == by_short["items"]


def test_check_prints_the_source_title(law_pack):
    path, _ = law_pack
    res = CliRunner(env={"COLUMNS": "400"}).invoke(app, ["check", "Under PITA.", "--on", "2026-03-01",
                                                         "--law", str(path)])
    assert "source: Nigeria Tax Act, 2025" in res.output and "tat.gov.ng" in res.output


def _printed(monkeypatch, fn, arg) -> str:
    from rich.console import Console

    from inforce import cli
    rec = Console(record=True, width=400)
    monkeypatch.setattr(cli, "console", rec)
    fn(arg)
    return rec.export_text()


def _diff(verified: bool, with_dates: int = 0) -> dict:
    v = {"version": "gazetted", "recordedAt": "2025-06-26", "verified": verified}
    return {"d1": "2025-12-31", "d2": "2026-01-07", "provisions": [], "provisionsWithRecordDates": with_dates,
            "acts": [{"short": "NTA", "akn": "akn/ng/act/2025/7", "d1": [v], "d2": [v], "changed": False}]}


def test_diff_unverified_footer_only_with_an_asterisk(monkeypatch):
    from inforce import cli
    assert "* unverified" not in _printed(monkeypatch, cli._print_diff, _diff(True))
    assert "* unverified" in _printed(monkeypatch, cli._print_diff, _diff(False))


def test_diff_has_no_empty_provision_level_line(monkeypatch):
    from inforce import cli
    out = _printed(monkeypatch, cli._print_diff, _diff(True))
    assert "Provision level" not in out and "provisions with record dates" not in out
    assert "None of the 3 provisions with record dates differs" in _printed(
        monkeypatch, cli._print_diff, _diff(True, with_dates=3))


def _brief(unverified: bool, truth: bool) -> dict:
    t = [{"was": "CRA", "endedOn": "2026-01-01", "now": None, "nowRef": None}] if truth else []
    return {"target": "x.py", "on": "2026-03-01", "verdict": "STALE" if truth else "CURRENT", "truth": t,
            "why": [], "rests_on_it": [], "repo": None, "recheck": [], "unverified": unverified}


@pytest.mark.parametrize("unverified,truth,shown", [(True, True, True), (True, False, False), (False, True, False)])
def test_brief_footer_only_with_an_asterisk(monkeypatch, unverified, truth, shown):
    from inforce import cli
    out = _printed(monkeypatch, cli._print_brief, _brief(unverified, truth))
    assert ("* marks rules not yet verified against the Act's text." in out) is shown
    assert ("*" in out.replace("* marks", "")) is shown
    assert "the law pack's rules are not yet verified" not in out
