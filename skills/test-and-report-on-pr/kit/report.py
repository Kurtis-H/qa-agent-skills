"""Build the QA report for a pull request from a test run, and refuse a report that breaks the rules.

    python report.py RUN_DIR [--evidence-base URL]

RUN_DIR holds:
  plan.json              the test cases (see plan.example.json)
  results/playwright.json  Playwright's JSON reporter output (web cases)
  results/android/<case>/  junit.xml, video.mp4 and *.png for Android cases (android-run.sh)
  verdicts.json          the agent's call on each case that didn't simply pass

It writes RUN_DIR/report.md (the PR comment) and RUN_DIR/report.html (the full report,
with every video and screenshot), and exits 1, writing neither, if any rule is broken:

  - every case in the plan has an outcome: passed, failed, blocked or manual
  - a failed case links the bug filed for it
  - a blocked case ("couldn't finish") says why; a manual case says what to check
  - a case can't be called passed when a run of it failed, or failed when every run passed
  - every automated case that ran has a video and a screenshot, pass or fail
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

# Playwright colors its errors for a terminal; a comment shows the codes as junk.
ANSI = re.compile(r"\x1b\[[0-9;]*m")

STATUSES = ("failed", "blocked", "manual", "flaky", "passed")
LABEL = {
    "passed": "Passed",
    "failed": "Failed",
    "flaky": "Flaky",
    "blocked": "Couldn't finish",
    "manual": "Needs a manual check",
}


@dataclass
class Run:
    """One run of a case on one platform."""

    platform: str
    outcome: str  # passed | failed | skipped | flaky
    error: str = ""
    videos: list[str] = field(default_factory=list)
    screenshots: list[str] = field(default_factory=list)
    traces: list[str] = field(default_factory=list)


@dataclass
class Case:
    id: str
    title: str
    why: str
    kind: str
    platforms: list[str]
    steps: list[str]
    expected: str
    runs: list[Run] = field(default_factory=list)
    status: str = ""
    bug: str = ""
    reason: str = ""
    check: str = ""
    note: str = ""
    actual: str = ""
    not_run: dict[str, str] = field(default_factory=dict)  # platform -> why it couldn't run there


class RuleError(Exception):
    pass


def _rel(path: str, run_dir: Path) -> str:
    p = Path(path)
    try:
        return str(p.resolve().relative_to(run_dir.resolve()))
    except ValueError:
        return str(p)


def playwright_runs(report: dict, run_dir: Path) -> dict[str, list[Run]]:
    """Map case id -> runs, from Playwright's JSON reporter. A test's title starts with its case id."""
    out: dict[str, list[Run]] = {}

    def walk(suite: dict) -> None:
        for spec in suite.get("specs", []):
            case_id = spec["title"].split(" ", 1)[0]
            for test in spec.get("tests", []):
                results = test.get("results", [])
                if not results:
                    continue
                last = results[-1]
                status = test.get("status")  # expected | unexpected | flaky | skipped
                outcome = {"expected": "passed", "unexpected": "failed", "flaky": "flaky"}.get(status, "skipped")
                run = Run(platform=test.get("projectName", ""), outcome=outcome)
                for r in results:
                    for err in r.get("errors", []) or ([r["error"]] if r.get("error") else []):
                        msg = ANSI.sub("", err.get("message") or "").strip()
                        if msg and not run.error:
                            run.error = msg.splitlines()[0][:300]
                for a in last.get("attachments", []):
                    if not a.get("path"):
                        continue
                    rel = _rel(a["path"], run_dir)
                    ctype = a.get("contentType", "")
                    if ctype.startswith("video/"):
                        run.videos.append(rel)
                    elif ctype.startswith("image/"):
                        run.screenshots.append(rel)
                    elif a.get("name") == "trace":
                        run.traces.append(rel)
                # A video made from the trace (trace_video.py) when Playwright recorded none.
                if not run.videos:
                    for folder in {Path(p).parent for p in run.traces}:
                        run.videos += [_rel(str(v), run_dir) for v in sorted((run_dir / folder).glob("*.mp4"))]
                out.setdefault(case_id, []).append(run)
        for child in suite.get("suites", []):
            walk(child)

    for suite in report.get("suites", []):
        walk(suite)
    return out


def android_runs(android_dir: Path, run_dir: Path) -> dict[str, list[Run]]:
    """Map case id -> runs, from android-run.sh's folders: <case>/junit.xml, video.mp4, *.png."""
    out: dict[str, list[Run]] = {}
    if not android_dir.is_dir():
        return out
    for case_dir in sorted(p for p in android_dir.iterdir() if p.is_dir()):
        junit = case_dir / "junit.xml"
        if not junit.exists():
            continue
        root = ET.parse(junit).getroot()
        cases = list(root.iter("testcase"))
        failure = next((f for c in cases for f in list(c.iter("failure")) + list(c.iter("error"))), None)
        run = Run(platform="android", outcome="failed" if failure is not None or not cases else "passed")
        if failure is not None:
            run.error = (failure.get("message") or failure.text or "").strip().splitlines()[0][:300]
        run.videos = [_rel(str(p), run_dir) for p in sorted(case_dir.glob("*.mp4"))]
        run.screenshots = [_rel(str(p), run_dir) for p in sorted(case_dir.glob("*.png"))]
        out.setdefault(case_dir.name, []).append(run)
    return out


def load(run_dir: Path) -> tuple[dict, list[Case]]:
    plan = json.loads((run_dir / "plan.json").read_text())
    verdicts_path = run_dir / "verdicts.json"
    verdicts = json.loads(verdicts_path.read_text()) if verdicts_path.exists() else {}
    pw_path = run_dir / "results" / "playwright.json"
    runs = playwright_runs(json.loads(pw_path.read_text()), run_dir) if pw_path.exists() else {}
    for k, v in android_runs(run_dir / "results" / "android", run_dir).items():
        runs.setdefault(k, []).extend(v)

    cases = []
    for c in plan["cases"]:
        case = Case(
            id=c["id"],
            title=c["title"],
            why=c.get("why", ""),
            kind=c.get("kind", "automated"),
            platforms=c.get("platforms", []),
            steps=c.get("steps", []),
            expected=c.get("expected", ""),
            runs=runs.get(c["id"], []),
        )
        v = verdicts.get(case.id, {})
        case.bug, case.reason, case.check = v.get("bug", ""), v.get("reason", ""), v.get("check", "")
        case.note, case.actual = v.get("note", ""), v.get("actual", "")
        planned_not_run = plan.get("platforms_not_run", {})
        case.not_run = {p: why for p, why in planned_not_run.items() if p in case.platforms} | v.get("not_run", {})
        case.status = v.get("status") or _status_from_runs(case)
        cases.append(case)
    unknown = set(verdicts) - {c.id for c in cases}
    if unknown:
        raise RuleError(f"verdicts for cases that aren't in the plan: {', '.join(sorted(unknown))}")
    return plan, cases


def _status_from_runs(case: Case) -> str:
    outcomes = {r.outcome for r in case.runs if r.outcome != "skipped"}
    if not outcomes:
        return ""
    if "failed" in outcomes:
        return "failed"
    if "flaky" in outcomes:
        return "flaky"
    return "passed"


def check(cases: list[Case], triage: bool = False) -> list[str]:
    """Every broken rule, as a sentence. Empty means the report may be written."""
    problems = []
    for c in cases:
        ran = [r for r in c.runs if r.outcome != "skipped"]
        outcomes = {r.outcome for r in ran}
        if c.status not in STATUSES:
            problems.append(
                f"{c.id} has no outcome: it didn't run, and verdicts.json doesn't call it blocked or manual"
                if not c.status
                else f"{c.id}: unknown status {c.status!r}"
            )
            continue
        if c.status == "failed" and not c.bug and not triage:
            problems.append(f"{c.id} failed but links no bug: file one and put its URL in verdicts.json")
        if c.status == "blocked" and not c.reason:
            problems.append(f"{c.id} couldn't finish but doesn't say why")
        if c.status == "manual" and not c.check:
            problems.append(f"{c.id} needs a manual check but doesn't say what to check")
        for platform, why in c.not_run.items():
            if not why:
                problems.append(f"{c.id} didn't run on {platform} but doesn't say why")
        if c.status == "passed" and "failed" in outcomes:
            problems.append(f"{c.id} is called passed, but a run of it failed")
        if c.status == "passed" and not ran and c.kind == "automated":
            problems.append(f"{c.id} is called passed, but it never ran")
        if c.status == "failed" and ran and outcomes == {"passed"}:
            problems.append(f"{c.id} is called failed, but every run of it passed")
        if c.kind == "automated" and c.platforms and c.status in ("passed", "failed", "flaky"):
            missing = set(c.platforms) - {r.platform for r in ran} - set(c.not_run)
            if missing:
                problems.append(f"{c.id} didn't run on {', '.join(sorted(missing))}: run it, or call it blocked")
        for r in ran:
            if not r.videos:
                problems.append(f"{c.id} on {r.platform} has no video")
            if not r.screenshots:
                problems.append(f"{c.id} on {r.platform} has no screenshot")
    return problems


# ---------------------------------------------------------------- writing


def _link(path: str, base: str) -> str:
    return f"{base.rstrip('/')}/{path}" if base else path


def _evidence_md(c: Case, base: str, bundle_only: bool = False) -> str:
    if bundle_only:  # files have no URL of their own; the comment links the bundle once
        return ""
    bits = []
    for r in c.runs:
        if r.outcome == "skipped":
            continue
        parts = [f"[video]({_link(v, base)})" for v in r.videos[:1]]
        parts += [f"[screenshot]({_link(s, base)})" for s in r.screenshots[-1:]]
        if r.outcome != "passed":  # traces are large: keep them for runs that went wrong
            parts += [f"[trace]({_link(t, base)})" for t in r.traces[:1]]
        bits.append(f"{r.platform}: {', '.join(parts)}")
    return "; ".join(bits)


def markdown(plan: dict, cases: list[Case], base: str = "", triage: bool = False) -> str:
    by = {s: [c for c in cases if c.status == s] for s in STATUSES}
    pr = plan.get("pr", {})
    bundle_only = not base and bool(plan.get("report_url"))
    head = (
        f"## QA report: {len(by['passed'])} passed · {len(by['failed'])} failed · "
        f"{len(by['blocked'])} couldn't finish · {len(by['manual'])} need a manual check"
    )
    if by["flaky"]:
        head += f" · {len(by['flaky'])} flaky"
    skipped = sorted({p for c in cases for p in c.not_run})
    if skipped:
        head += f" · not run on {', '.join(skipped)}"
    out = [head, ""]
    sha = pr.get("head_sha", "")[:7]
    out.append(
        f"Tested {pr.get('title', 'this pull request')}"
        + (f" at `{sha}`" if sha else "")
        + f", {len(cases)} cases on {', '.join(plan.get('platforms', [])) or 'the planned platforms'}."
        + " Every automated case was recorded: video and screenshots, pass or fail."
    )
    if plan.get("report_url"):
        out.append(f"Every video, screenshot and trace: {plan['report_url']}")
    out.append("")

    if by["failed"]:
        out.append("### Failures")
        if triage and any(not c.bug for c in by["failed"]):
            out.append(
                "An automated run can't tell a product bug from a broken test. Before anything is filed, "
                "a person (or the QA skill) re-runs the case, reads the trace and checks it against main."
            )
        for c in by["failed"]:
            out.append(f"**{c.id} {c.title}**: " + (f"bug {c.bug}" if c.bug else "needs triage, no bug filed yet"))
            out.extend(f"{i}. {s}" for i, s in enumerate(c.steps, 1))
            actual = c.actual or next((r.error for r in c.runs if r.error), "")
            out.append(f"Expected: {c.expected} · Actual: {actual}")
            ev = _evidence_md(c, base, bundle_only)
            if ev:
                out.append(f"Evidence: {ev}")
            out.append("")
    if by["flaky"]:
        out.append("### Flaky (failed, then passed on a re-run; needs a look)")
        out.extend(f"- **{c.id} {c.title}**: {c.note or 'see the report'}" for c in by["flaky"])
        out.append("")
    partial = [(c, p, why) for c in cases if c.status != "blocked" for p, why in c.not_run.items()]
    if by["blocked"] or partial:
        out.append("### Couldn't finish")
        out.extend(f"- **{c.id} {c.title}**: {c.reason}" for c in by["blocked"])
        reasons: dict[str, list[str]] = {}
        for c, p, why in partial:
            reasons.setdefault(f"{p}: {why}", []).append(c.id)
        out.extend(f"- Not run on {k} ({', '.join(ids)})" for k, ids in reasons.items())
        out.append("")
    if by["manual"]:
        out.append("### Needs a manual check")
        out.extend(f"- **{c.id} {c.title}**: {c.check}" for c in by["manual"])
        out.append("")
    if by["passed"]:
        out.append(f"<details><summary>Passed ({len(by['passed'])})</summary>\n")
        for c in by["passed"]:
            ev = _evidence_md(c, base, bundle_only)
            out.append(f"- **{c.id} {c.title}**" + (f" ({ev})" if ev else ""))
        out.append("\n</details>\n")
    if plan.get("not_tested"):
        out.append("### Not tested")
        out.extend(f"- {n}" for n in plan["not_tested"])
        out.append("")
    return "\n".join(out).rstrip() + "\n"


CSS = """
body{font:16px/1.5 system-ui,sans-serif;max-width:1100px;margin:0 auto;padding:24px;color:#18202e;background:#f6f7fb}
h1{font-size:26px;margin:0 0 6px}h2{font-size:20px;margin:28px 0 10px}
.sum{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0}.sum span{padding:6px 12px;border-radius:8px;font-weight:600;background:#fff;border:1px solid #dfe3ec}
.case{background:#fff;border:1px solid #dfe3ec;border-left:6px solid #9aa3b5;border-radius:10px;padding:14px 18px;margin:12px 0}
.case.failed{border-left-color:#c0362c}.case.passed{border-left-color:#1d7a46}.case.blocked{border-left-color:#a86b00}
.case.manual{border-left-color:#3858c7}.case.flaky{border-left-color:#a86b00}
.case h3{margin:0 0 4px;font-size:17px}.meta{color:#5b6478;font-size:14px}
.runs{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;margin-top:10px}
.run a img{width:48%;margin-right:2%}
.run{border:1px solid #e6e9f0;border-radius:8px;padding:8px}.run b{font-size:14px}
video,img{width:100%;border-radius:6px;border:1px solid #e6e9f0;margin-top:6px}
.err{font:13px/1.4 ui-monospace,monospace;background:#fbeeed;color:#8a2219;padding:6px 8px;border-radius:6px;white-space:pre-wrap}
"""


def html_report(plan: dict, cases: list[Case]) -> str:
    e = html.escape
    pr = plan.get("pr", {})
    counts = {s: sum(c.status == s for c in cases) for s in STATUSES}
    parts = [
        f"<!doctype html><meta charset=utf-8><title>QA report: {e(pr.get('title', ''))}</title><style>{CSS}</style>",
        f"<h1>QA report: {e(pr.get('title', ''))}</h1>",
        f"<p class=meta>{e(pr.get('repo', ''))} #{e(str(pr.get('number', '')))} at {e(pr.get('head_sha', '')[:7])}</p>",
        "<div class=sum>" + "".join(f"<span>{counts[s]} {LABEL[s].lower()}</span>" for s in STATUSES if counts[s]),
        "</div>",
    ]
    for s in STATUSES:
        group = [c for c in cases if c.status == s]
        if not group:
            continue
        parts.append(f"<h2>{LABEL[s]} ({len(group)})</h2>")
        for c in group:
            parts.append(f"<section class='case {s}' id='{e(c.id)}'><h3>{e(c.id)} {e(c.title)}</h3>")
            if c.why:
                parts.append(f"<p class=meta>Why: {e(c.why)}</p>")
            if c.bug:
                parts.append(f"<p>Bug: <a href='{e(c.bug)}'>{e(c.bug)}</a></p>")
            not_run = "; ".join(f"{p}: {why}" for p, why in c.not_run.items())
            for label, text in (
                ("Couldn't finish", c.reason),
                ("Not run on", not_run),
                ("Check by hand", c.check),
                ("Note", c.note),
            ):
                if text:
                    parts.append(f"<p><b>{label}:</b> {e(text)}</p>")
            if c.steps:
                parts.append("<ol>" + "".join(f"<li>{e(x)}</li>" for x in c.steps) + "</ol>")
            if c.expected:
                parts.append(f"<p><b>Expected:</b> {e(c.expected)}</p>")
            if c.actual:
                parts.append(f"<p><b>Actual:</b> {e(c.actual)}</p>")
            ran = [r for r in c.runs if r.outcome != "skipped"]
            if ran:
                parts.append("<div class=runs>")
                for r in ran:
                    parts.append(f"<div class=run><b>{e(r.platform)}: {e(r.outcome)}</b>")
                    if r.error:
                        parts.append(f"<div class=err>{e(r.error)}</div>")
                    for v in r.videos[:1]:
                        parts.append(f"<video controls preload=metadata src='{e(v)}'></video>")
                    for img in r.screenshots:  # each checkpoint, then the end of the case
                        parts.append(
                            f"<a href='{e(img)}'><img loading=lazy src='{e(img)}' alt='Screenshot of {e(c.id)}'></a>"
                        )
                    for t in r.traces[:1] if r.outcome != "passed" else []:
                        parts.append(
                            f"<p class=meta><a href='{e(t)}'>Trace</a> (open with npx playwright show-trace)</p>"
                        )
                    parts.append("</div>")
                parts.append("</div>")
            parts.append("</section>")
    if plan.get("not_tested"):
        parts.append("<h2>Not tested</h2><ul>" + "".join(f"<li>{e(n)}</li>" for n in plan["not_tested"]) + "</ul>")
    return "\n".join(parts) + "\n"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("run_dir", type=Path)
    ap.add_argument(
        "--evidence-base", default="", help="URL the run folder is published at, for the PR comment's links"
    )
    ap.add_argument(
        "--triage",
        action="store_true",
        help="an unattended run (CI): allow failures with no bug yet, and say they need triage",
    )
    args = ap.parse_args(argv)
    try:
        plan, cases = load(args.run_dir)
    except (RuleError, FileNotFoundError, json.JSONDecodeError) as err:
        print(f"report: {err}", file=sys.stderr)
        return 1
    problems = check(cases, triage=args.triage)
    if problems:
        print("report: not written, because:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    (args.run_dir / "report.md").write_text(markdown(plan, cases, args.evidence_base, triage=args.triage))
    (args.run_dir / "report.html").write_text(html_report(plan, cases))
    counts = {s: sum(c.status == s for c in cases) for s in STATUSES}
    print("report: " + ", ".join(f"{n} {LABEL[s].lower()}" for s, n in counts.items() if n))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
