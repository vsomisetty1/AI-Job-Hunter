"""scripts/validation_report.py: the Phase 11 report built from the app's records.

`summarize` and `render_markdown` are pure; they get API-shaped dictionaries here.
The smoke script runs the whole thing against the real server.
"""

import importlib.util

import pytest

from tests.conftest import BACKEND_DIR

SCRIPT = BACKEND_DIR.parent / "scripts" / "validation_report.py"


@pytest.fixture(scope="module")
def vr():
    spec = importlib.util.spec_from_file_location("validation_report", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def package(pid, company, platform, *, answers=(), changes=(), status="submitted"):
    return {
        "id": pid,
        "status": status,
        "company_name": company,
        "job_title": "Backend Engineer",
        "version_number": 1,
        "generated_at": f"2026-11-0{pid[-1]}T10:00:00Z",
        "job": {"source": platform, "company_name": company, "title": "Backend Engineer"},
        "answers": list(answers),
        "tailored_resume": {"changes": [{"section": s} for s in changes]},
    }


def answer(key, *, source="rules", needs_review=False, text="SECRET ANSWER TEXT"):
    return {"question_key": key, "source": source, "needs_review": needs_review, "answer": text}


def run(pid, status, *, error_kind=None, captcha=False, review=None, edits=None, at="1"):
    return {
        "id": f"s-{pid}-{at}",
        "package_id": pid,
        "status": status,
        "error_kind": error_kind,
        "queued_at": f"2026-11-1{at}T10:00:00Z",
        "edits": edits or {},
        "review": {"captcha": captcha, **(review or {})},
    }


REVIEW = {
    "fields_total": 20,
    "answers": [{}] * 14,
    "missing": [{"key": "k1", "label": "Are you willing to work on site?"}],
    "left_for_you": [
        {"status": "consent", "label": "I agree to the privacy policy"},
        {"status": "needs_you", "label": "Do you have a security clearance?"},
        {"status": "failed", "label": "Location (City)"},
    ],
}


def application(pid, **milestones):
    return {"package_id": pid, "submitted_at": "2026-11-12T10:00:00Z", **milestones}


@pytest.fixture()
def summary(vr):
    packages = [
        package(
            "p1", "Acme", "greenhouse",
            answers=[answer("why_company", source="user"), answer("salary", needs_review=True)],
            changes=["skills", "skills", "experience"],
        ),
        package("p2", "Globex", "lever", changes=["summary"]),
        package("p3", "Initech", "ashby"),
        package("p4", "Hooli", "greenhouse", status="approved"),
    ]  # fmt: skip
    runs = [
        run("p1", "failed", error_kind="timeout", at="1"),
        run("p1", "submitted", review=REVIEW, edits={"k1": "Yes"}, at="2"),
        run("p2", "failed", error_kind="unconfirmed", captcha=True),
        run("p3", "submitted"),
    ]
    apps = [
        application("p1", responded_at="2026-11-14T10:00:00Z", first_interview_at="2026-11-20"),
        application("p3"),
    ]
    return vr.summarize(runs, packages, apps)


def test_one_row_per_prepared_package_with_its_latest_run(summary):
    rows = {r["company"]: r for r in summary["applications"]}
    assert set(rows) == {"Acme", "Globex", "Initech", "Hooli"}
    acme = rows["Acme"]
    assert acme["runs"] == 2 and acme["result"] == "submitted"
    assert (acme["fields"], acme["filled"], acme["missing"]) == (20, 14, 1)
    assert (acme["left_for_you"], acme["failed_fields"], acme["review_edits"]) == (2, 1, 1)
    assert (acme["answers_edited"], acme["answers_still_open"]) == (1, 1)
    assert acme["resume_changes"] == {"skills": 2, "experience": 1}
    assert acme["outcome"] == "interview"
    assert rows["Globex"]["result"] == "not confirmed" and rows["Globex"]["captcha"] is True
    assert rows["Initech"]["outcome"] == "no reply yet"
    assert rows["Hooli"]["result"] == "not started" and rows["Hooli"]["outcome"] == "—"


def test_totals_and_exit_criteria(summary):
    t = summary["totals"]
    assert (t["prepared"], t["submitted"], t["not_confirmed"], t["captcha"]) == (4, 2, 1, 1)
    assert t["submitted_by_platform"] == {"greenhouse": 1, "lever": 0, "ashby": 1}
    assert t["replied"] == 1 and t["duplicate_submissions"] == 0
    assert set(summary["exit_criteria"].values()) == {False, True}
    assert summary["exit_criteria"]["at least one per platform"] is False


def test_the_four_tracking_questions(summary):
    assert {"platform": "greenhouse", "what": "timeout", "count": 1} in summary["failures"]
    assert {"platform": "lever", "what": "unconfirmed", "count": 1} in summary["failures"]
    assert summary["answers_edited"] == [
        {"platform": "greenhouse", "what": "why_company", "count": 1}
    ]
    assert summary["answers_still_open"] == [
        {"platform": "greenhouse", "what": "salary", "count": 1}
    ]
    labels = {(r["what"], r["label"]) for r in summary["fields_not_handled"]}
    assert ("missing", "Are you willing to work on site?") in labels
    assert ("failed", "Location (City)") in labels and (
        "consent",
        "I agree to the privacy policy",
    ) in labels
    by_section = {r["section"]: r for r in summary["resume_changes_vs_outcome"]}
    assert by_section["skills"] == {"section": "skills", "replied": 2.0, "no reply": 0.0}


def test_a_second_submission_for_one_application_is_flagged(vr):
    s = vr.summarize(
        [run("p1", "submitted", at="1"), run("p1", "submitted", at="2")],
        [package("p1", "Acme", "lever")],
        [],
    )
    assert s["totals"]["duplicate_submissions"] == 1
    assert s["exit_criteria"]["no duplicate submission"] is False


def test_anonymised_report_hides_companies_and_never_shows_answers(vr, summary):
    full = vr.render_markdown(summary, anonymise=False)
    anon = vr.render_markdown(summary, anonymise=True)
    assert "Acme" in full and "Contains personal data" in full
    for name in ("Acme", "Globex", "Initech", "Hooli"):
        assert name not in anon
    assert "Company A" in anon and "Company D" in anon
    assert "SECRET ANSWER TEXT" not in full and "SECRET ANSWER TEXT" not in anon
    assert "check before committing" in anon


def test_empty_data_says_so(vr):
    s = vr.summarize([], [], [])
    assert s["totals"]["prepared"] == 0
    assert "No applications yet" in vr.render_markdown(s, anonymise=True)


def test_company_letters_continue_past_z(vr):
    assert [vr._letters(i) for i in (0, 25, 26, 27)] == ["A", "Z", "AA", "AB"]
