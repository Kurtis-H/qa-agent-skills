"""The test-and-report-on-pr kit's report builder: what it accepts, what it refuses, and what it writes."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

KIT = Path(__file__).parent.parent / "skills" / "test-and-report-on-pr" / "kit"
_spec = importlib.util.spec_from_file_location("pr_report_kit", KIT / "report.py")
report = importlib.util.module_from_spec(_spec)
sys.modules["pr_report_kit"] = report  # dataclasses look the module up by name
_spec.loader.exec_module(report)


def pw_test(project, status, video=True, shot=True, error=""):
    att = []
    if video:
        att.append({"name": "video", "contentType": "video/webm", "path": f"results/evidence/{project}/video.webm"})
    if shot:
        att.append({"name": "screenshot", "contentType": "image/png", "path": f"results/evidence/{project}/end.png"})
    att.append({"name": "trace", "contentType": "application/zip", "path": f"results/evidence/{project}/trace.zip"})
    res = {"status": "passed" if status == "expected" else "failed", "attachments": att}
    if error:
        res["errors"] = [{"message": error + "\n  at line 3"}]
    return {"projectName": project, "status": status, "results": [res]}


def make_run(tmp_path, cases, tests, verdicts=None, android=None, not_tested=None):
    plan = {
        "pr": {"repo": "o/r", "number": 7, "title": "Add promo codes", "head_sha": "abcdef1234"},
        "platforms": ["chromium", "mobile-chrome"],
        "cases": cases,
        "not_tested": not_tested or [],
    }
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    specs = [{"title": f"{cid} {title}", "tests": t} for cid, title, t in tests]
    (tmp_path / "results").mkdir()
    (tmp_path / "results" / "playwright.json").write_text(json.dumps({"suites": [{"specs": specs, "suites": []}]}))
    if verdicts is not None:
        (tmp_path / "verdicts.json").write_text(json.dumps(verdicts))
    for case_id, (xml, files) in (android or {}).items():
        d = tmp_path / "results" / "android" / case_id
        d.mkdir(parents=True)
        (d / "junit.xml").write_text(xml)
        for f in files:
            (d / f).write_bytes(b"x")
    return tmp_path


def case(cid, kind="automated", platforms=("chromium", "mobile-chrome")):
    return {
        "id": cid,
        "title": f"behavior {cid}",
        "why": "changed",
        "kind": kind,
        "platforms": list(platforms),
        "steps": ["open the page", "do the thing"],
        "expected": "it works",
    }


BOTH_PASS = [pw_test("chromium", "expected"), pw_test("mobile-chrome", "expected")]
ONE_FAILS = [pw_test("chromium", "expected"), pw_test("mobile-chrome", "unexpected", error="Error: expected 'Saved'")]


def build(run_dir):
    plan, cases = report.load(run_dir)
    return plan, cases, report.check(cases)


def test_a_clean_run_writes_both_reports(tmp_path):
    run = make_run(
        tmp_path,
        [case("TC-01"), case("TC-02"), case("TC-03", kind="manual", platforms=()), case("TC-04")],
        [("TC-01", "a", BOTH_PASS), ("TC-02", "b", ONE_FAILS)],
        verdicts={
            "TC-02": {
                "status": "failed",
                "bug": "https://github.com/o/r/issues/9",
                "actual": "Nothing saved on a phone",
            },
            "TC-03": {"status": "manual", "check": "VoiceOver reads the error"},
            "TC-04": {"status": "blocked", "reason": "the payments sandbox was down"},
        },
        not_tested=["Real payments: no sandbox account"],
    )
    assert report.main([str(run), "--evidence-base", "https://example.com/run"]) == 0
    md = (run / "report.md").read_text()
    assert md.startswith("## QA report: 1 passed · 1 failed · 1 couldn't finish · 1 need a manual check")
    # failures first, with their bug, steps, expected/actual and evidence
    assert (
        md.index("### Failures")
        < md.index("### Couldn't finish")
        < md.index("### Needs a manual check")
        < md.index("<details>")
    )
    assert "https://github.com/o/r/issues/9" in md and "1. open the page" in md
    assert "Actual: Nothing saved on a phone" in md
    assert "https://example.com/run/results/evidence/mobile-chrome/video.webm" in md
    assert "mobile-chrome/trace.zip" in md and "chromium/trace.zip" not in md  # traces only for runs that went wrong
    assert "the payments sandbox was down" in md and "VoiceOver reads the error" in md
    assert "### Not tested" in md and "Real payments" in md
    page = (run / "report.html").read_text()
    assert page.count("<video") == 4  # every run of every case that ran, pass or fail
    assert "issues/9" in page


def test_the_failure_reason_comes_from_the_run_when_no_actual_is_given(tmp_path):
    run = make_run(
        tmp_path,
        [case("TC-01")],
        [("TC-01", "a", ONE_FAILS)],
        verdicts={"TC-01": {"status": "failed", "bug": "https://x/issues/1"}},
    )
    plan, cases, problems = build(run)
    assert problems == []
    assert "Actual: Error: expected 'Saved'" in report.markdown(plan, cases)


@pytest.mark.parametrize(
    "tests, verdicts, expected",
    [
        ([("TC-01", "a", ONE_FAILS)], {}, "TC-01 failed but links no bug"),
        ([], {}, "TC-01 has no outcome"),
        ([], {"TC-01": {"status": "blocked"}}, "TC-01 couldn't finish but doesn't say why"),
        ([], {"TC-01": {"status": "manual"}}, "TC-01 needs a manual check but doesn't say what to check"),
        (
            [("TC-01", "a", ONE_FAILS)],
            {"TC-01": {"status": "passed"}},
            "TC-01 is called passed, but a run of it failed",
        ),
        ([], {"TC-01": {"status": "passed"}}, "TC-01 is called passed, but it never ran"),
        (
            [("TC-01", "a", BOTH_PASS)],
            {"TC-01": {"status": "failed", "bug": "u"}},
            "TC-01 is called failed, but every run of it passed",
        ),
        ([("TC-01", "a", BOTH_PASS[:1])], {}, "TC-01 didn't run on mobile-chrome"),
        (
            [("TC-01", "a", [pw_test("chromium", "expected", video=False), BOTH_PASS[1]])],
            {},
            "TC-01 on chromium has no video",
        ),
        (
            [("TC-01", "a", [pw_test("chromium", "expected", shot=False), BOTH_PASS[1]])],
            {},
            "TC-01 on chromium has no screenshot",
        ),
        ([], {"TC-01": {"status": "done"}}, "TC-01: unknown status 'done'"),
    ],
)
def test_it_refuses_a_report_that_breaks_a_rule(tmp_path, tests, verdicts, expected, capsys):
    run = make_run(tmp_path, [case("TC-01")], tests, verdicts=verdicts)
    assert report.main([str(run)]) == 1
    assert expected in capsys.readouterr().err
    assert not (run / "report.md").exists() and not (run / "report.html").exists()


def test_verdicts_for_cases_not_in_the_plan_are_refused(tmp_path, capsys):
    run = make_run(
        tmp_path, [case("TC-01")], [("TC-01", "a", BOTH_PASS)], verdicts={"TC-99": {"status": "manual", "check": "x"}}
    )
    assert report.main([str(run)]) == 1
    assert "TC-99" in capsys.readouterr().err


def test_flaky_is_its_own_section(tmp_path):
    flaky = [pw_test("chromium", "flaky"), pw_test("mobile-chrome", "expected")]
    run = make_run(
        tmp_path,
        [case("TC-01")],
        [("TC-01", "a", flaky)],
        verdicts={"TC-01": {"status": "flaky", "note": "timed out once"}},
    )
    plan, cases, problems = build(run)
    assert problems == []
    md = report.markdown(plan, cases)
    assert "1 flaky" in md.splitlines()[0] and "### Flaky" in md and "timed out once" in md


def test_android_runs_come_from_junit_and_the_recording(tmp_path):
    ok = '<testsuites><testsuite><testcase name="flow"/></testsuite></testsuites>'
    bad = '<testsuites><testsuite><testcase name="flow"><failure message="Element not found: Buy"/></testcase></testsuite></testsuites>'
    run = make_run(
        tmp_path,
        [case("TC-05", platforms=("android",)), case("TC-06", platforms=("android",))],
        [],
        verdicts={"TC-06": {"status": "failed", "bug": "https://x/issues/2"}},
        android={"TC-05": (ok, ["video.mp4", "end.png"]), "TC-06": (bad, ["video.mp4", "end.png"])},
    )
    plan, cases, problems = build(run)
    assert problems == []
    by = {c.id: c for c in cases}
    assert by["TC-05"].status == "passed" and by["TC-05"].runs[0].videos == ["results/android/TC-05/video.mp4"]
    assert by["TC-06"].runs[0].error == "Element not found: Buy"


def test_an_android_run_without_a_recording_is_refused(tmp_path):
    ok = '<testsuites><testsuite><testcase name="flow"/></testsuite></testsuites>'
    run = make_run(tmp_path, [case("TC-05", platforms=("android",))], [], android={"TC-05": (ok, ["end.png"])})
    *_, problems = build(run)
    assert problems == ["TC-05 on android has no video"]


def test_html_escapes_what_the_page_under_test_put_in_errors(tmp_path):
    tests = [pw_test("chromium", "unexpected", error="<script>alert(1)</script>"), pw_test("mobile-chrome", "expected")]
    run = make_run(
        tmp_path,
        [case("TC-01")],
        [("TC-01", "a", tests)],
        verdicts={"TC-01": {"status": "failed", "bug": "https://x/issues/3"}},
    )
    plan, cases, _ = build(run)
    page = report.html_report(plan, cases)
    assert "<script>alert" not in page and "&lt;script&gt;" in page


def test_a_platform_that_couldnt_run_is_reported_not_hidden(tmp_path):
    run = make_run(tmp_path, [case("TC-01")], [("TC-01", "a", BOTH_PASS[:1])], verdicts={})
    plan = json.loads((run / "plan.json").read_text())
    plan["platforms_not_run"] = {"mobile-chrome": "no phone emulation on this runner"}
    (run / "plan.json").write_text(json.dumps(plan))
    plan, cases, problems = build(run)
    assert problems == []
    md = report.markdown(plan, cases)
    assert "### Couldn't finish" in md and "Not run on mobile-chrome: no phone emulation on this runner (TC-01)" in md
    assert md.splitlines()[0].endswith("· not run on mobile-chrome")


def test_a_platform_skipped_without_a_reason_is_refused(tmp_path):
    run = make_run(
        tmp_path,
        [case("TC-01")],
        [("TC-01", "a", BOTH_PASS[:1])],
        verdicts={"TC-01": {"not_run": {"mobile-chrome": ""}}},
    )
    *_, problems = build(run)
    assert "TC-01 didn't run on mobile-chrome but doesn't say why" in problems


def test_an_unattended_run_reports_a_failure_as_needing_triage(tmp_path):
    run = make_run(tmp_path, [case("TC-01")], [("TC-01", "a", ONE_FAILS)], verdicts={})
    assert report.main([str(run), "--triage"]) == 0
    md = (run / "report.md").read_text()
    assert "**TC-01 behavior TC-01**: needs triage, no bug filed yet" in md
    assert "re-runs the case, reads the trace and checks it against main" in md


def test_triage_mode_still_refuses_everything_else(tmp_path, capsys):
    run = make_run(
        tmp_path,
        [case("TC-01"), case("TC-02")],
        [("TC-01", "a", [pw_test("chromium", "unexpected", video=False), BOTH_PASS[1]])],
        verdicts={},
    )
    assert report.main([str(run), "--triage"]) == 1
    err = capsys.readouterr().err
    assert "TC-01 on chromium has no video" in err and "TC-02 has no outcome" in err
    assert "links no bug" not in err


def test_a_comment_with_only_a_bundle_link_has_no_dead_per_file_links(tmp_path):
    # A CI run uploads the run folder as one artifact: a single file in it has no URL of
    # its own, so the comment links the bundle once and doesn't list paths that 404.
    run = make_run(tmp_path, [case("TC-01")], [("TC-01", "a", ONE_FAILS)], verdicts={})
    plan, cases, _ = build(run)
    plan["report_url"] = "https://github.com/o/r/actions/runs/1"
    md = report.markdown(plan, cases, triage=True)
    assert "Every video, screenshot and trace: https://github.com/o/r/actions/runs/1" in md
    assert "Evidence:" not in md and "[video](" not in md
    # With a base URL, each file is still linked.
    md = report.markdown(plan, cases, "https://x.test/run", triage=True)
    assert "[video](https://x.test/run/" in md


def test_a_playwright_error_reaches_the_comment_without_terminal_colors(tmp_path):
    # Playwright colors its error messages for the terminal; in a PR comment the escape
    # codes show up as junk like "[2mexpect([22m".
    colored = "Error: \x1b[2mexpect(\x1b[22m\x1b[31mlocator\x1b[39m\x1b[2m).\x1b[22mtoBeVisible\x1b[2m()\x1b[22m failed"
    run = make_run(
        tmp_path,
        [case("TC-01")],
        [("TC-01", "a", [pw_test("chromium", "unexpected", error=colored), BOTH_PASS[1]])],
        verdicts={},
    )
    plan, cases, _ = build(run)
    md = report.markdown(plan, cases, triage=True)
    assert "Actual: Error: expect(locator).toBeVisible() failed" in md
    assert "\x1b" not in md and "\x1b" not in report.html_report(plan, cases)
