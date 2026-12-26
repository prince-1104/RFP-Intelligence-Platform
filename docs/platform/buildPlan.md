# Tender Platform: Build Plan

This file tracks what is built and what comes next. The prompts and details for each step are in
`promptPlan.md`. The specification is `architecture.md`. Setup and paste-ready prompts for Claude Projects are in
`claudeProject.md`.

Status on 26 December 2026: **5 of 53 steps built**. 0.4 is waiting for review.

## How we work

1. One step at a time, each on its own branch and pull request.
2. A step is done only when all of these are true: its tests pass on real PostgreSQL where needed, the
   tests fail when the code is broken on purpose, lint and types are clean, and Prince has reviewed it.
3. 🟠 and 🔴 steps need Prince to read the code line by line.
4. Nobody starts a step that someone else is doing. Write the owner in the table first.
5. We stop at each gate. A failed gate is fixed before new work starts.

## Batches

| # | Batch | Steps | Done when | Needed from Prince | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | Safe database base | 0.1, 0.2, 0.3a, 0.3b | Docker starts with the restricted role; the pipeline runs without cloud storage | Edit `.env`, run Docker once | Merged |
| 2 | Tenant isolation | 0.4 to 0.7 | Two tenants cannot see each other's rows, files or vectors | Review 0.5, 0.6, 0.7 | **In review**: 0.4 |
| 3 | Login and roles | 0.8 to 0.10 | A SuperAdmin can create two tenants, and both can log in | Review 0.8, 0.9 | |
| 4 | First screens and company profile | 0.11 to 0.14 | A vendor fills in and verifies a profile in the browser | Try it with one invented company | |
| 5 | Q&A and isolation tests | 0.15, 0.16 | **Gate 0** | Demo and sign-off | |
| 6 | Upload and read | 1.1 to 1.4 | A real tender ZIP is unpacked, read and searchable | 3 sample tenders | |
| 7 | Hindi and criteria | 1.5 to 1.7 | Criteria come out with page and exact quote | Development AI key, review 1.7 | |
| 8 | Rules, verdict, summary | 1.8 to 1.10 | The verdict table matches the tender expert's view | Tender expert, review 1.8 | |
| 9 | Approval workflow and screens | 1.11, 1.12 | A user gets a verdict and approves it in the browser | Review 1.11 | |
| 10 | Accuracy | 1.13 | **Gate 1**: targets met, zero false "Qualified" | 30 labelled tenders | |
| 11 | Tender search | 2.1 to 2.7 | **Gate 2**: 14 clean daily runs | Written permission from GeM and NIC, or a paid feed | |
| 12 | Email and alerts | 3.1 to 3.3 | **Gate 3** | Mail account and domain | |
| 13 | Proposal | 4.1 to 4.5 | **Gate 4** | Expert reads 3 generated packs | |
| 14 | Hardening and pilot | 5.1 to 5.5 | **Gate 5** | Server, domain, 3 to 5 pilot vendors | |

Built only if pilot vendors ask: 2.8 live window, 2.9 paid feed, 3.4 Gmail and Outlook.

## Step log

| Step | Built by | Date | Result | Reviewed |
| --- | --- | --- | --- | --- |
| 0.1 Cursor rules | Zoya | 24 Dec | Matches the plan exactly | |
| 0.2 CI pipeline | Zoya | 24 Dec | One fix needed: `astral-sh/setup-uv@v10` does not exist, now `v10.4.2` | |
| 0.3a Database roles | Claude | 26 Dec | 29 new tests, two of them for the worker startup check. Real worker and API refuse an unsafe role in prod. Full Docker stack healthy on a new and on an existing database | Merged by Prince, 26 Dec |
| 0.3b Local file storage | Claude | 26 Dec | 22 new tests. With no R2 settings, ingest, chunk, index and search work on the sample folder, on the host and in Docker. In Docker, index and search needed `SEARCH__MODEL_CACHE_DIR=/app/model-cache`, because the value in `.env.example` is not writable there (older problem, not fixed here). One extra setting, `LOCAL_STORAGE_SIGNING_KEY`, signs the links | Merged by Prince, 26 Dec |
| 0.4 Tenants and users tables | Claude | 26 Dec | 25 new tests. Six tables, migration 0005, `PlatformError` and the audit `record()`. `create-app-role` runs on every deployment and granted UPDATE and DELETE on `audit_log` again, so it now takes them back too | |

## Only Prince can do these

They do not block batches 1 to 5. Start them now, because each takes weeks.

- [ ] Make the GitHub repository private. It is public today.
- [ ] Write to GeM and NIC for permission to use their tender lists.
- [ ] Collect 30 real tenders and find a tender expert to label them. The template comes from the early step in
      `claudeProject.md`.
