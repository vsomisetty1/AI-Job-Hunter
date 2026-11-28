# Real-world validation (Phase 11)

Status: **not started**. This file is the Phase 11 deliverable: what happened when the app
was used for 10–20 real applications on Greenhouse, Lever and Ashby, and what was fixed
because of it. Its findings are the evidence the later phases need, above all autonomous
applications (Phase 17) and self-tuning (Phase 19): what fails, what still needs a person,
and what converts (PROJECT_STATE.md section 13).

**Anonymised.** This file is committed: no names, contact details, answer texts or resume
contents. Companies are "Company A", "Company B", ... with their platform. The full report
with personal data stays in the git-ignored `validation-output/`.

## 1. Exit criteria

| Criterion | Status |
|---|---|
| At least 10 confirmed submissions | |
| At least one per platform (Greenhouse, Lever, Ashby) | |
| No wrong or duplicate submission | |
| Every application's outcome recorded (reply, interview, rejection, offer, or none after 14 days) | |
| Findings table filled; each finding fixed, accepted as a limitation, or moved to a phase | |

## 2. Protocol (each application)

1. Back up: `./scripts/backup.sh`.
2. Pick a job you really want; **Generate package**; read the tailored resume and letter;
   fix every answer marked **needs your input**; **Approve**.
3. **Fill application form**. Natively with `AUTOMATION_HEADLESS=false` to watch it and solve
   a CAPTCHA; in Docker it runs headless.
4. On the review screen, note what was missing, left for you or wrong *before* fixing it.
5. Submit with confirmation; note the result and whether the confirmation email arrived.
6. Record every reply, interview, rejection or offer on **Interviews** as it happens.
7. Once a week, regenerate the numbers (section 9) and update this file.

Full step-by-step: [LOCAL_VALIDATION_CHECKLIST.md](LOCAL_VALIDATION_CHECKLIST.md).

## 3. Application log

From `scripts/validation_report.py --anonymised` ("Applications" table), plus the columns the
app cannot know.

| # | Platform | Company | Role | Fields | Filled | Missing | Left for you | Failed | Review edits | Answers edited / open | CAPTCHA | Result | Confirmation email | Outcome | Minutes spent |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | | | | | | | | | | | | | | | |

## 4. Where automation fails

Failed runs by platform and kind (report: "Where automation failed"), and what you saw.

| Platform | Kind | Count | What happened | Fix or decision |
|---|---|---|---|---|
| | | | | |

## 5. Answers that needed manual editing

Report: "Answers you edited" and "Answers still marked needs your input". The question key
says which kind of question (for example `why_company`, `salary`, `experience:<skill>`).
Every question that recurs here is a candidate for the **applicant vault and answer library**,
the first Phase 11 fix: answered once, reused automatically.

| Question key | Platform | Times edited | Why the generated answer was not usable | Fix (answer library / vault, setting, Phase 13 company facts, Phase 14 AI) |
|---|---|---|---|---|
| | | | | |

## 6. Resume changes and outcomes

Report: "Resume changes vs outcome". **Descriptive only:** 10–20 applications cannot show
which changes cause replies. Note changes you reverted or would not have made.

| Section | Mean changes (replied) | Mean changes (no reply) | Observations |
|---|---|---|---|
| | | | |

## 7. Form fields not detected or not answered

Report: "Form fields not filled by the app". Group similar labels; check that no label
reveals personal data before committing.

| Platform | Status (missing / needs you / consent / skipped / failed) | Field (generalised label) | Count | Fix (matcher concept, adapter, standing answer, stays manual) |
|---|---|---|---|---|
| | | | | |

## 8. Findings and fixes

Every finding gets a row; nothing is fixed silently.

| # | Finding | Platform | Evidence (application #, report table) | Fix | Commit | Status |
|---|---|---|---|---|---|---|
| 1 | | | | | | |

## 9. Regenerating the numbers

With the backend running (`./scripts/dev.sh` or Docker Compose):

```bash
python3 scripts/validation_report.py --anonymised
```

It reads the app's own records (automation runs, review reports, package answers, resume
changes, recorded outcomes) and writes `validation-output/real-world/report.md` (personal),
`report-anonymised.md` and `report.json`. Paste the anonymised tables into sections 3–7,
then add what only you know (confirmation emails, minutes spent, why an answer was wrong).

## 10. Conclusions

To be written at the end of Phase 11. They should cover:
- the failure rate per platform, and which failures are fixable;
- the questions that will always need you, which become the exceptions queue (Phase 16),
  and the ones the vault and answer library can take over (Phase 11);
- whether the score of the jobs you applied to relates to replies, which is the starting
  point for the Phase 17 threshold;
- which inbox messages and calendar invites arrived, which is the test set for Phase 12.
