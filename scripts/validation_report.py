#!/usr/bin/env python3
"""Phase 11 real-world validation report, built from what the app already recorded.

For every application you prepared (an approved or submitted package), it collects:
  * where automation failed (run status, error kind, CAPTCHA, attempts);
  * which package answers you edited and which still needed your input;
  * which resume changes were made, next to the outcome (reply, interview, offer);
  * which form fields were not filled (missing, left for you, failed), by label.

Usage (backend running; from the repository root, any Python 3.11+):

    python scripts/validation_report.py                    # writes validation-output/real-world/
    python scripts/validation_report.py --anonymised       # also prints tables to paste
                                                           # into REAL_WORLD_VALIDATION.md

Writes report.json, report.md (personal: companies, titles, field labels; the folder is
git-ignored) and report-anonymised.md (companies replaced by "Company A", "Company B", ...).
Answer texts are never included. Field labels are kept in the anonymised report because
they show what the forms ask; check them before committing anything.

With AUTH_MODE=api_key, set the API_KEY environment variable. Reads only; changes nothing.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any
from urllib import error, request

API = "http://127.0.0.1:8000/api/v1"
ROOT = Path(__file__).resolve().parents[1]
PREPARED = ("approved", "submitted")
LEFT_FOR_YOU = ("needs_you", "consent", "skipped")  # the app will not guess these
EXIT_MIN_SUBMITTED = 10
PLATFORMS = ("greenhouse", "lever", "ashby")


# ------------------------------------------------------------------ fetch layer
def _get(api: str, path: str) -> Any:
    # http(s) only: main() refuses any other scheme.
    req = request.Request(api + path, headers={"Accept": "application/json"})  # noqa: S310
    key = os.environ.get("API_KEY")
    if key:
        req.add_header("X-API-Key", key)
    try:
        with request.urlopen(req, timeout=60) as resp:  # noqa: S310 (loopback API, http only)
            return json.loads(resp.read())
    except error.HTTPError as exc:
        raise SystemExit(f"GET {path} failed: HTTP {exc.code} {exc.read()[:200]!r}") from exc
    except error.URLError as exc:
        raise SystemExit(
            f"Cannot reach the backend at {api}: {exc.reason}. Is it running?"
        ) from exc


def _pages(api: str, path: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    offset = 0
    sep = "&" if "?" in path else "?"
    while True:
        page = _get(api, f"{path}{sep}limit=200&offset={offset}")
        items += page["items"]
        offset += len(page["items"])
        if not page["items"] or offset >= page["total"]:
            return items


def fetch(api: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """(submission details, package details, pipeline items) from the running backend."""
    runs = [
        _get(api, f"/automation/submissions/{s['id']}")
        for s in _pages(api, "/automation/submissions")
    ]
    with_runs = {r["package_id"] for r in runs if r.get("package_id")}
    packages = [
        _get(api, f"/packages/{p['id']}")
        for p in _pages(api, "/packages")
        if p["status"] in PREPARED or p["id"] in with_runs
    ]
    applications = _get(api, "/applications")
    return runs, packages, applications


# --------------------------------------------------------------- pure summary
def summarize(
    submissions: list[dict[str, Any]],
    packages: list[dict[str, Any]],
    applications: list[dict[str, Any]],
) -> dict[str, Any]:
    """Everything the report shows, from API responses only (no I/O)."""
    runs_by_pkg: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in sorted(submissions, key=lambda s: s.get("queued_at") or ""):
        runs_by_pkg[s.get("package_id") or ""].append(s)
    app_by_pkg = {a["package_id"]: a for a in applications if a.get("package_id")}

    rows: list[dict[str, Any]] = []
    edited_answers: Counter[tuple[str, str]] = Counter()
    unanswered: Counter[tuple[str, str]] = Counter()
    not_handled: Counter[tuple[str, str, str]] = Counter()
    failures: Counter[tuple[str, str]] = Counter()
    duplicates = 0

    for pkg in sorted(packages, key=lambda p: p.get("generated_at") or ""):
        job = pkg.get("job") or {}
        platform = job.get("source") or "unknown"
        runs = runs_by_pkg.get(pkg["id"], [])
        last = runs[-1] if runs else None
        review = (last or {}).get("review") or {}
        answers = pkg.get("answers") or []
        edited = [a for a in answers if a.get("source") == "user"]
        for a in edited:
            edited_answers[(platform, a.get("question_key") or "custom question")] += 1
        for a in answers:
            if a.get("needs_review"):
                unanswered[(platform, a.get("question_key") or "custom question")] += 1
        left = review.get("left_for_you") or []
        for f in left:
            not_handled[(platform, f.get("status") or "?", f.get("label") or "(no label)")] += 1
        for f in review.get("missing") or []:
            not_handled[(platform, "missing", f.get("label") or "(no label)")] += 1
        for r in runs:
            if r["status"] == "failed":
                failures[(platform, r.get("error_kind") or "unknown")] += 1
        if sum(r["status"] == "submitted" for r in runs) > 1:
            duplicates += 1
        changes = Counter(
            c.get("section") or "?" for c in (pkg.get("tailored_resume") or {}).get("changes") or []
        )
        app = app_by_pkg.get(pkg["id"]) or {}
        rows.append(
            {
                "company": pkg.get("company_name") or job.get("company_name") or "?",
                "title": pkg.get("job_title") or job.get("title") or "?",
                "platform": platform,
                "package_status": pkg["status"],
                "package_version": pkg.get("version_number", 1),
                "runs": len(runs),
                "result": _result(last),
                "captcha": any(((r.get("review") or {}).get("captcha")) for r in runs),
                "fields": review.get("fields_total"),
                "filled": len(review.get("answers") or []) if review else None,
                "missing": len(review.get("missing") or []) if review else None,
                "left_for_you": sum(f.get("status") in LEFT_FOR_YOU for f in left)
                if review
                else None,
                "failed_fields": sum(f.get("status") == "failed" for f in left) if review else None,
                "review_edits": len((last or {}).get("edits") or {}),
                "answers": len(answers),
                "answers_edited": len(edited),
                "answers_still_open": sum(bool(a.get("needs_review")) for a in answers),
                "resume_changes": dict(changes),
                "outcome": _outcome(app),
            }
        )

    submitted = [r for r in rows if r["result"] == "submitted"]
    per_platform = Counter(r["platform"] for r in submitted)
    return {
        "applications": rows,
        "totals": {
            "prepared": len(rows),
            "submitted": len(submitted),
            "submitted_by_platform": {p: per_platform.get(p, 0) for p in PLATFORMS},
            "not_confirmed": sum(r["result"] == "not confirmed" for r in rows),
            "failed": sum(r["result"].startswith("failed") for r in rows),
            "captcha": sum(r["captcha"] for r in rows),
            "duplicate_submissions": duplicates,
            "replied": sum(r["outcome"] not in ("—", "no reply yet") for r in submitted),
        },
        "exit_criteria": {
            f"at least {EXIT_MIN_SUBMITTED} confirmed submissions": len(submitted)
            >= EXIT_MIN_SUBMITTED,
            "at least one per platform": all(per_platform.get(p, 0) for p in PLATFORMS),
            "no duplicate submission": duplicates == 0,
        },
        "failures": _table(failures),
        "answers_edited": _table(edited_answers),
        "answers_still_open": _table(unanswered),
        "fields_not_handled": _table(not_handled),
        "resume_changes_vs_outcome": _changes_vs_outcome(submitted),
    }


def _result(run: dict[str, Any] | None) -> str:
    if run is None:
        return "not started"
    status = run["status"]
    if status == "failed":
        kind = run.get("error_kind") or "unknown"
        return "not confirmed" if kind == "unconfirmed" else f"failed ({kind})"
    return status.replace("_", " ")


def _outcome(app: dict[str, Any]) -> str:
    if not app or not app.get("submitted_at"):
        return "—"
    for key, label in (
        ("offer_at", "offer"),
        ("first_interview_at", "interview"),
        ("rejected_at", "rejected"),
        ("withdrawn_at", "withdrawn"),
        ("responded_at", "replied"),
    ):
        if app.get(key):
            return label
    return "no reply yet"


def _table(counter: Counter[Any]) -> list[dict[str, Any]]:
    out = []
    for key, n in counter.most_common():
        names = ("platform", "what", "label")[: len(key)]
        out.append({**dict(zip(names, key, strict=True)), "count": n})
    return out


def _changes_vs_outcome(submitted: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Mean resume changes per section, for submissions with and without a reply.
    Descriptive only: a handful of applications cannot show what causes replies."""
    groups: dict[str, list[dict[str, int]]] = {"replied": [], "no reply": []}
    for r in submitted:
        replied = r["outcome"] not in ("—", "no reply yet")
        groups["replied" if replied else "no reply"].append(r["resume_changes"])
    sections = sorted({s for g in groups.values() for c in g for s in c})
    rows = []
    for section in sections:
        row: dict[str, Any] = {"section": section}
        for name, changes in groups.items():
            row[name] = (
                round(sum(c.get(section, 0) for c in changes) / len(changes), 1)
                if changes
                else None
            )
        rows.append(row)
    return rows


# ------------------------------------------------------------------ rendering
def render_markdown(summary: dict[str, Any], *, anonymise: bool) -> str:
    apps = summary["applications"]
    names: dict[str, str] = {}
    if anonymise:
        for r in apps:
            names.setdefault(r["company"], f"Company {_letters(len(names))}")

    def company(name: str) -> str:
        return names.get(name, name) if anonymise else name

    t = summary["totals"]
    out = [
        "# Real-world validation report" + (" (anonymised)" if anonymise else ""),
        "",
        f"Generated {time.strftime('%Y-%m-%d %H:%M')} from the app's own records."
        + ("" if anonymise else " Contains personal data: keep it private."),
        "",
    ]
    if not apps:
        out.append("No applications yet: approve a package and fill its form first.")
        return "\n".join(out) + "\n"
    by_platform = ", ".join(f"{p} {n}" for p, n in t["submitted_by_platform"].items())
    out += [
        "## Totals",
        "",
        f"- Prepared: {t['prepared']}; submitted: {t['submitted']} ({by_platform})",
        f"- Not confirmed: {t['not_confirmed']}; failed: {t['failed']}; "
        f"CAPTCHA seen: {t['captcha']}",
        f"- Duplicate submissions: {t['duplicate_submissions']}; replies so far: {t['replied']}",
        "",
        "Exit criteria: "
        + "; ".join(
            f"{k}: {'yes' if v else 'not yet'}" for k, v in summary["exit_criteria"].items()
        ),
        "",
        "## Applications",
        "",
        "| # | Platform | Company | Role | Fields | Filled | Missing | Left for you | Failed "
        "| Review edits | Answers edited / open | CAPTCHA | Result | Outcome |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for i, r in enumerate(apps, 1):
        cells = [
            str(i), r["platform"], company(r["company"]), r["title"],
            _n(r["fields"]), _n(r["filled"]), _n(r["missing"]), _n(r["left_for_you"]),
            _n(r["failed_fields"]), str(r["review_edits"]),
            f"{r['answers_edited']} / {r['answers_still_open']}",
            "yes" if r["captcha"] else "no", r["result"], r["outcome"],
        ]  # fmt: skip
        out.append("| " + " | ".join(_cell(c) for c in cells) + " |")
    out += _section("Where automation failed", summary["failures"], ("platform", "what", "count"))
    out += _section("Answers you edited", summary["answers_edited"], ("platform", "what", "count"))
    out += _section(
        "Answers still marked needs your input",
        summary["answers_still_open"],
        ("platform", "what", "count"),
    )
    out += _section(
        "Form fields not filled by the app"
        + (" (labels: check before committing)" if anonymise else ""),
        summary["fields_not_handled"],
        ("platform", "what", "label", "count"),
    )
    out += [
        "",
        "## Resume changes vs outcome",
        "",
        "Mean number of changes per section, submissions with a reply vs without.",
        "Descriptive only: with this few applications it cannot show which changes help.",
        "",
    ]
    rows = summary["resume_changes_vs_outcome"]
    if rows:
        out += ["| Section | Replied | No reply |", "|---|---|---|"]
        out += [
            f"| {_cell(r['section'])} | {_n(r['replied'])} | {_n(r['no reply'])} |" for r in rows
        ]
    else:
        out.append("No submitted applications with resume changes yet.")
    return "\n".join(out) + "\n"


def _section(title: str, rows: list[dict[str, Any]], cols: tuple[str, ...]) -> list[str]:
    out = ["", f"## {title}", ""]
    if not rows:
        return [*out, "None."]
    out += ["| " + " | ".join(c.capitalize() for c in cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(_cell(str(r.get(c, ""))) for c in cols) + " |" for r in rows]
    return out


def _letters(i: int) -> str:
    s = ""
    i += 1
    while i:
        i, rem = divmod(i - 1, 26)
        s = chr(65 + rem) + s
    return s


def _n(v: Any) -> str:
    return "—" if v is None else str(v)


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")[:120]


# -------------------------------------------------------------------- main
def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--api", default=API, help=f"backend API base URL (default {API})")
    parser.add_argument("--out", default=str(ROOT / "validation-output" / "real-world"))
    parser.add_argument("--anonymised", action="store_true", help="print the anonymised report")
    args = parser.parse_args()
    if not args.api.startswith(("http://", "https://")):
        parser.error("--api must be an http(s) URL")
    summary = summarize(*fetch(args.api.rstrip("/")))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    (out / "report.md").write_text(render_markdown(summary, anonymise=False), encoding="utf-8")
    anonymised = render_markdown(summary, anonymise=True)
    (out / "report-anonymised.md").write_text(anonymised, encoding="utf-8")
    t = summary["totals"]
    print(
        f"{t['prepared']} prepared, {t['submitted']} submitted; reports in {out}", file=sys.stderr
    )
    if args.anonymised:
        print(anonymised)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
