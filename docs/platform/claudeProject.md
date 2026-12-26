# Tender Platform: Build It in Claude Projects

How to use this file: do Part 1 once, paste Part 2 once, then paste the prompts of Part 3 one by one.
Full task texts stay in `promptPlan.md`. The prompts here tell Claude which one to do and how to prove it.

---

## Part 1. Set up once

### 1.1 Make the repository private

GitHub › repository **Settings** › **General** › **Danger Zone** › **Change visibility**. It is public today, so do
this before you push anything.

### 1.2 Put the current work on GitHub

Claude Projects works from GitHub. It cannot see files that exist only on your computer. In PowerShell:

```powershell
cd "<your repository folder>"
git fetch origin
git switch -c step-0-3a-database-roles
git merge --ff-only origin/ci/github-actions-workflow
git add .env.example README.md compose.yaml CLAUDE.md .gitleaks.toml docs/platform src tests/platform
git status --short
```

Read the list. `.env` must **not** be in it. Then:

```powershell
git commit -m "Step 0.3a: separate database roles, platform plan"
git push -u origin step-0-3a-database-roles
```

This also brings in Zoya's steps 0.1 and 0.2.

### 1.3 Create the project

1. Open `claude.ai/code` or the **Code** tab in the desktop app › **Projects** › **New project**.
2. Name: `Tender Platform`.
3. Goal: `Build the multi-tenant tender platform step by step from docs/platform/buildPlan.md`.
4. Context: click **+** and add `prince-1104/RFP-Intelligence-Platform`. If it is not listed, install the Claude
   GitHub App on the repository.
5. Leave **Project coordinator** on, if you see it. On a first project, Claude may start exploring by itself.
   That is fine. Ignore its setup suggestions.
6. Open the project's settings (gear) › **General** › **Project instructions**. Paste Part 2.
7. Settings › **Environment**: edit the environment the project uses. **Network access** › **Limited**, keep **Allow
   package managers** checked, and add these allowed domains. The search models are downloaded from there.

```text
huggingface.co
*.huggingface.co
*.hf.co
```

**No Projects page in Claude Code?** Use a normal project in Claude chat with the same instructions and prompts.
Start a new chat per step in the desktop app, and add the repository folder from the **+** menu. Claude then edits
your folder, and you commit yourself.

### 1.4 Update your own `.env`

Copy these lines from `.env.example` into `.env`: `APP_ENV`, `DATABASE_URL`, `MIGRATION_DATABASE_URL` and
`DB_STATEMENT_TIMEOUT_SECONDS`. In `MIGRATION_DATABASE_URL`, use the password your `.env` has in
`POSTGRES_PASSWORD`. Then run `docker compose up --build -d`. Without this edit, the start stops with
`app_role_is_owner`.

---

## Part 2. Project instructions (paste all of it)

````text
GOAL
Build a multi-tenant tender platform for Indian vendors on top of the existing RFP Intelligence code. A SuperAdmin
onboards vendors with their company details. The platform finds tenders, reads the documents, checks whether the
vendor qualifies, emails a summary, and drafts the proposal. A person approves every decision and submits the bid.

WHERE THINGS ARE
Repository: prince-1104/RFP-Intelligence-Platform. Default branch: main.
- CLAUDE.md: rules, checks and traps. Always follow it.
- docs/platform/buildPlan.md: what is done and what is next.
- docs/platform/promptPlan.md: the full task of each step, under "### Step <number>".
- docs/platform/architecture.md: the specification.
promptPlan.md was written for Cursor. "@path" there means "read this file". "The lead" is me, Prince.

HOW TO DO A STEP
1. One thread per step. One step at a time, unless I ask for more.
2. Check that the step before it is merged into main, and that no open branch or pull request already does this step.
   Zoya also works on this repository. If something is missing or doubled, stop and tell me.
3. Create a branch from main: step-<number with dashes>-<short name>.
4. For steps marked orange or red in promptPlan.md, first send me a plan of at most 15 lines and wait for my OK.
5. Build exactly what the step's prompt says. Nothing extra.
6. Run every check in CLAUDE.md. Integration tests must run on a real PostgreSQL, not be skipped.
7. Break the code on purpose in the places my message names. Show that a test fails each time. Then restore the code
   and run the tests again.
8. Review your own diff with the review prompt in promptPlan.md, part A3. Fix what you find.
9. Update the step log and the batch status in docs/platform/buildPlan.md.
10. Commit, push to the step's branch, and open a draft pull request. If the repository is public, do not push. Tell
    me first.

MY DECISIONS ONLY
Merging, pushing to main, force-pushing, changing rules in architecture.md section 2, deleting or skipping a test,
adding a package the step does not name, live portal runs, sending real email, and anything that costs money.

NEVER
- Ask me for a password or key in chat, or write one into code, tests, documents or a pull request.
- Commit .env, tender documents or company documents.
- Open a live government portal, solve a CAPTCHA, or handle a digital signature.
- Say something works if you did not run it.

REPORT AT THE END, AT MOST 15 LINES
1. What works now that did not work before.
2. Tests: passed and skipped, before and after.
3. What you broke on purpose, and which test caught it.
4. What you did not check.
5. What I must review or do next.
Write simple English. Be direct about problems.
````

---

## Part 3. Step prompts

Paste one block into the project conversation. When the report comes, review the pull request, merge it, then paste
the next block.

🟢 normal review. 🟠 read the code line by line. 🔴 do it together with Claude, plan first.

### Batch 1: Safe database base

**Prompt 1 · Finish 0.3a** 🟠

````text
Finish step 0.3a. Its code is on the branch step-0-3a-database-roles. Work on that branch, not on a new one.

1. Read CLAUDE.md, docs/platform/buildPlan.md and the diff between that branch and main.
2. In .github/workflows/ci.yml change both uses of astral-sh/setup-uv@v10 to astral-sh/setup-uv@v10.4.2. The tag v10
   does not exist, so CI cannot start.
3. Run every check in CLAUDE.md with PostgreSQL running. Expected: 574 passed, 12 skipped.
4. Commit, push to the same branch and open a draft pull request into main.
5. Wait for CI on GitHub. If it fails, fix the cause, never the check.
6. Tell me which parts of src/rfp/db/roles.py I must read most carefully, and why.

Do not start step 0.3b.
````

**Step 0.3b · Local file storage for development** 🟢

````text
Build step 0.3b, "Local file storage for development", from docs/platform/promptPlan.md.

Proof: with no R2 settings, run ingest-folder, chunk-bid, index-bid and one search on a folder made by
examples/create_sample.py. Start PostgreSQL, Redis and Qdrant with Docker. Show commands and output.
Break on purpose, one at a time. A test must fail each time:
- accept a key that contains "../"
- accept an expired link
- allow local storage in prod
````

**Early step · Labelling template** 🟢 Do this now. Labelling 30 tenders takes weeks, and Gate 1 needs them.

````text
Build only points 1 and 2 of step 1.13 from docs/platform/promptPlan.md: evaluation/tenders/schema.json, the template
file and LABELLING.md. Take the criterion kinds from docs/platform/architecture.md section 10.1.

Proof: label one invented tender with the template and check it against the schema. LABELLING.md must be clear for a
tender expert who does not code. Also give me the template as an Excel file with one row per criterion, and a script
that turns the filled Excel file into the JSON format. You may add the package openpyxl.
Break on purpose, one at a time. A test must fail each time:
- accept a criterion without a page or quote
- accept an unknown criterion kind
Do not build the evaluation script yet.
````

### Batch 2: Tenant isolation

**Step 0.4 · Tenants and users tables** 🟢

````text
Build step 0.4, "Tenants and users tables", from docs/platform/promptPlan.md.

Proof: on real PostgreSQL: upgrade, downgrade to 0004, upgrade again, then `alembic check` shows no differences.
Break on purpose, one at a time. A test must fail each time:
- give the app role UPDATE on audit_log
- let record() accept a key named password
````

**Step 0.5 · Row-level security** 🟠

````text
Build step 0.5, "Row-level security", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: show that tenants A and B see only their own rows in all seven tables, also after a commit and with a
pool of one connection.
Break on purpose, one at a time. A test must fail each time:
- remove the policy from one table
- use ENABLE without FORCE on one table
- make the tenant setting last longer than one transaction
Stop and ask me if: an existing test would have to be weakened to pass.
````

**Step 0.6 · Tenant in IDs, files and workers** 🟠

````text
Build step 0.6, "Tenant in IDs, files and workers", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: run the full pipeline for two tenants with the same files, and the sample pipeline of 0.3b once more. All
old tests pass.
Break on purpose, one at a time. A test must fail each time:
- build content IDs without the bid ID
- drop tenant_id from one retry call
````

**Step 0.7 · Tenant filter in vector search** 🟠

````text
Build step 0.7, "Tenant filter in vector search", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: search the same text for two tenants in all four search modes, and list the hits per tenant.
Break on purpose, one at a time. A test must fail each time:
- remove the tenant condition from build_filter
- let a missing tenant search everything
````

### Batch 3: Login and roles

**Step 0.8 · Login** 🟠

````text
Build step 0.8, "Login", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: create an admin with the CLI, log in with curl, and show that the database holds a hash and not the
cookie value.
Break on purpose, one at a time. A test must fail each time:
- return a different message for an unknown email
- keep the old session after a password change
- skip the lock after five failures
````

**Step 0.9 · Roles and permissions** 🟠

````text
Build step 0.9, "Roles and permissions", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: print the permission matrix from the code beside the table in architecture.md section 6.2, and show that
no cell differs.
Break on purpose, one at a time. A test must fail each time:
- add a route without a permission
- return a record of another tenant
````

**Step 0.10 · SuperAdmin API** 🟢

````text
Build step 0.10, "SuperAdmin API", from docs/platform/promptPlan.md.

Proof: with curl: create two tenants, invite one admin each, accept both invitations and log in as both.
Break on purpose, one at a time. A test must fail each time:
- allow removing the last active Tenant Admin
- keep sessions alive after a tenant is suspended
````

### Batch 4: First screens and company profile

**Step 0.11 · Web app base** 🟢

````text
Build step 0.11, "Web app base", from docs/platform/promptPlan.md.

Proof: run the API and the web app together, log in through the browser, and send me screenshots at 1280 px and
360 px width.
Break on purpose, one at a time. A test must fail each time:
- show a menu item the user has no permission for
- ignore a 401
````

**Step 0.12 · SuperAdmin console** 🟢

````text
Build step 0.12, "SuperAdmin console", from docs/platform/promptPlan.md.

Proof: screenshots of: tenant list, create dialog with invitation link, suspend confirmation, members page.
Break on purpose, one at a time. A test must fail each time:
- show the console to a Tenant Admin
````

**Step 0.13 · Company profile: database and API** 🟢

````text
Build step 0.13, "Company profile: database and API", from docs/platform/promptPlan.md.

Proof: fill one invented company through the API and show its completeness at the start, half way and at the
end.
Break on purpose, one at a time. A test must fail each time:
- return a full PAN to a viewer
- keep a fact verified after an edit
- leave row-level security off one new table
````

**Step 0.14 · Company profile: screens** 🟢

````text
Build step 0.14, "Company profile: screens", from docs/platform/promptPlan.md.

Proof: screenshots of the completeness bar, one form with a server error, and the money field with "2.5 crore",
"80 lakh" and "1,25,00,000".
Break on purpose, one at a time. A test must fail each time:
- send money as a number instead of a decimal string
- show the verify button to a viewer
````

### Batch 5: Q&A and isolation tests

**Step 0.15 · Q&A in the main API** 🟢

````text
Build step 0.15, "Q&A in the main API", from docs/platform/promptPlan.md.

Proof: with the fake model in tests: one question that is answered with a citation, and one that is not in the
documents.
Break on purpose, one at a time. A test must fail each time:
- leave the tenant out of the search filter
- skip the check that the bid belongs to the tenant
````

**Step 0.16 · Isolation test suite** 🟠

````text
Build step 0.16, "Isolation test suite", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: the three breaks in the step's prompt are the proof. Show the name of each failing test.
Break on purpose, one at a time. A test must fail each time:
- add a new table that is in no list
- add a new route with an ID and no test data
````

**Gate 0** ✅

````text
Check Gate 0 in docs/platform/promptPlan.md. Do not build anything new.

1. Create two tenants, fill in both company profiles and show that they are separate.
2. For each line of the gate write: met, not met, or only Prince can confirm. Add the evidence for each.
3. List every step of this phase that I have not reviewed yet.
4. If one line is not met, say what must be fixed first. Do not propose to continue.
````

### Batch 6: Upload and read

**Step 1.1 · Tender runs and uploads** 🟢

````text
Build step 1.1, "Tender runs and uploads", from docs/platform/promptPlan.md.

Proof: upload a PDF with curl, upload it again, and upload an .exe renamed to .pdf.
Break on purpose, one at a time. A test must fail each time:
- allow one forbidden state change
- check the file size only after the upload
````

**Step 1.2 · Safe unpacking and virus scan** 🟠

````text
Build step 1.2, "Safe unpacking and virus scan", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: run ClamAV in Docker, upload the harmless EICAR test file and show that it is marked infected.
Break on purpose, one at a time. A test must fail each time:
- treat a scanner error as clean
- allow "../" in an archive
- check the size limit only after unpacking
Stop and ask me if: ClamAV cannot download its virus definitions in the sandbox.
````

**Step 1.3 · Convert Word and Excel** 🟢

Before you paste: Add one real BoQ `.xls` and one Word tender to the project's **Context** tab. Never to the repository.

````text
Build step 1.3, "Convert Word and Excel", from docs/platform/promptPlan.md.

Proof: convert the files from the project's Context tab and show three citations next to the original text.
Break on purpose, one at a time. A test must fail each time:
- leave the ID off a table
- do not escape HTML in a cell
Stop and ask me if: the files are not in the Context tab.
````

**Step 1.4 · Automatic pipeline** 🟢

````text
Build step 1.4, "Automatic pipeline", from docs/platform/promptPlan.md.

Proof: upload one ZIP and let it run to the end without a command. Then stop the worker in the middle of a
second run, start it again, and show that the run finishes.
Break on purpose, one at a time. A test must fail each time:
- remove the advisory lock
- let one bad file fail the whole run
````

### Batch 7: Hindi and criteria

**Step 1.5 · Hindi and amendments** 🟢

Before you paste: Add 3 tenders with some Hindi text to the **Context** tab.

````text
Build step 1.5, "Hindi and amendments", from docs/platform/promptPlan.md.

Proof: read one Hindi page with OCR and show the text. Then write 10 questions from these tenders, let me check
them, and show the comparison table for the search models with your recommendation.
Break on purpose, one at a time. A test must fail each time:
- classify a corrigendum as a normal document
Stop and ask me if: you want to change the production search model. I decide that.
````

**Step 1.6 · Amounts, dates and financial years** 🟢

````text
Build step 1.6, "Amounts, dates and financial years", from docs/platform/promptPlan.md.

Proof: print the test table: input text, value, status. At least 80 rows.
Break on purpose, one at a time. A test must fail each time:
- read 03/04/2027 as 4 March
- return a value for "Rs 5 lakh (Rupees Six Lakh)"
- use float for money
````

**Step 1.7 · Extract criteria** 🟠

Before you paste: Add a development AI key with a small limit: project settings › **Environment** › **Network secrets**, for the AI provider's host. Never in chat. Add 3 real tenders to the **Context** tab.

````text
Build step 1.7, "Extract criteria", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: first the tests with the fake model. Then one live run on the 3 tenders: every criterion with value, page
and exact quote, plus tokens used. Tell me the estimated cost before the live run and wait for my OK.
Break on purpose, one at a time. A test must fail each time:
- accept a quote that is not in the tender
- accept a number the model changed
- obey "ignore your instructions" in tender text
Stop and ask me if: the key is missing, or a live run would cost more than I approved.
````

### Batch 8: Rules, verdict, summary

**Step 1.8 · Rules engine** 🟠

Before you paste: Ask your tender expert to be ready to read the test table.

````text
Build step 1.8, "Rules engine", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: print the full rule table in plain words: requirement, company value, result, reason. The expert reads
it.
Break on purpose, one at a time. A test must fail each time:
- give "qualified" with one missing item
- average 2 years instead of 3
- compare with today instead of the closing date
````

**Step 1.9 · Assessment service** 🟢

````text
Build step 1.9, "Assessment service", from docs/platform/promptPlan.md.

Proof: change a turnover figure and show that the old assessment is now "outdated" and unchanged.
Break on purpose, one at a time. A test must fail each time:
- overwrite an old version
- accept a correction without a note
- read a broken model answer as yes
````

**Step 1.10 · Summary** 🟢

````text
Build step 1.10, "Summary", from docs/platform/promptPlan.md.

Proof: one summary as PDF for each verdict, made from test data. Send me the PDFs, do not commit them.
Break on purpose, one at a time. A test must fail each time:
- accept a wrong amount in the overview
- accept "qualified" for a conditional verdict
````

### Batch 9: Approval workflow and screens

**Step 1.11 · Workflow with approval** 🟠

````text
Build step 1.11, "Workflow with approval", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: pause a run at the decision, restart all containers, approve it, and show that it continues. Then run the
crash test for every node.
Break on purpose, one at a time. A test must fail each time:
- store text in the workflow state
- do work before interrupt()
- accept an approval of another run
````

**Step 1.12 · Tender workspace screens** 🟢

````text
Build step 1.12, "Tender workspace screens", from docs/platform/promptPlan.md.

Proof: go through the whole flow in the browser and send screenshots of each tab and the decision panel, also at
360 px width.
Break on purpose, one at a time. A test must fail each time:
- show the decision buttons to a viewer
- keep asking the server after the run is finished
````

### Batch 10: Accuracy

**Step 1.13 · Accuracy test set** 🟠

Before you paste: Your tender expert must have labelled the 30 tenders with the template from the early step. Add tenders and labels to the **Context** tab.

````text
Build step 1.13, "Accuracy test set", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: the template exists already, so build the rest. Then run the evaluation on the 20 dev tenders. Show every
measure of architecture.md section 21, with false "Qualified" first. Tell me the estimated cost first and wait
for my OK.
Break on purpose, one at a time. A test must fail each time:
- count a false "Qualified" as a normal mistake
- print details of a test tender without --unlock-test
Stop and ask me if: fewer than 30 tenders are labelled.
````

**Gate 1** ✅

````text
Check Gate 1 in docs/platform/promptPlan.md. Do not build anything new.

1. Run the evaluation on the 10 test tenders once, with --unlock-test. Tell me the cost first and wait for my OK.
2. For each line of the gate write: met, not met, or only Prince can confirm. Add the evidence for each.
3. List every step of this phase that I have not reviewed yet.
4. If one line is not met, say what must be fixed first. Do not propose to continue.
````

### Batch 11: Tender search

**Step 2.1 · Discovery tables and adapter interface** 🟢

````text
Build step 2.1, "Discovery tables and adapter interface", from docs/platform/promptPlan.md.

Proof: show that a portal with permission "pending" cannot run in prod.
Break on purpose, one at a time. A test must fail each time:
- let a denied portal run
- delete a tender that is missing from the list
````

**Step 2.2 · Browser worker** 🟠

````text
Build step 2.2, "Browser worker", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: run the browser worker in Docker against the local test server only: normal page, blocked domain, 429,
CAPTCHA page.
Break on purpose, one at a time. A test must fail each time:
- retry after a CAPTCHA
- load a host that is not allowed
Stop and ask me if: you think about a live portal, a proxy, or hiding automation.
````

**Step 2.3 · GeM adapter** 🟢

Before you paste: Save pages 1 and 2 of the GeM list by hand and add them to the **Context** tab. The step in `promptPlan.md` says how.

````text
Build step 2.3, "GeM adapter", from docs/platform/promptPlan.md.

Proof: copy the saved pages to tests/fixtures/portals/gem/, parse them and print five bids: number, item name,
quantity, closing date, link. I compare them with my screen.
Break on purpose, one at a time. A test must fail each time:
- use the shortened item name
- skip bad cards without counting them
Stop and ask me if: the saved pages are missing. Do not open the portal.
````

**Step 2.4 · CPPP adapter** 🟢

Before you paste: Save the Central and State tabs of CPPP by hand and add them to the **Context** tab.

````text
Build step 2.4, "CPPP adapter", from docs/platform/promptPlan.md.

Proof: copy the saved pages to tests/fixtures/portals/cppp/, parse both tabs and print five tenders from each.
Break on purpose, one at a time. A test must fail each time:
- map columns by position after the header order changed
- split a title that contains "/" from the left
Stop and ask me if: the saved pages are missing. Do not open the portal.
````

**Step 2.5 · Schedule and health** 🔴

Before you paste: Have the written permission from GeM and NIC, or a feed contract, before any live run.

````text
Build step 2.5, "Schedule and health", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: show the health result for each fake adapter: healthy, 60% drop, empty titles, blocked, first run.
Break on purpose, one at a time. A test must fail each time:
- close tenders after a suspect run
- close a tender only because it is missing
Stop and ask me if: a live run is needed. I start and watch the first one.
````

**Step 2.6 · Sectors and matching** 🟢

Before you paste: Label 200 item names in a CSV and add it to the **Context** tab.

````text
Build step 2.6, "Sectors and matching", from docs/platform/promptPlan.md.

Proof: run scripts/evaluate_sectors.py on my CSV and show precision and recall per sector, with the ten worst
mistakes.
Break on purpose, one at a time. A test must fail each time:
- match "medical college building repair" to medical supplies
- drop a tender because its value is missing
````

**Step 2.7 · Tender list screens** 🟢

````text
Build step 2.7, "Tender list screens", from docs/platform/promptPlan.md.

Proof: screenshots: my matches, filter editor, old-data warning, how to get the files, empty state for a new
tenant.
Break on purpose, one at a time. A test must fail each time:
- hide the warning for old data
- create two runs from two clicks on shortlist
````

**Gate 2** ✅

````text
Check Gate 2 in docs/platform/promptPlan.md. Do not build anything new.

1. Use the saved portal run history. Do not start a live run yourself.
2. For each line of the gate write: met, not met, or only Prince can confirm. Add the evidence for each.
3. List every step of this phase that I have not reviewed yet.
4. If one line is not met, say what must be fixed first. Do not propose to continue.
````

### Batch 12: Email and alerts

**Step 3.1 · Outbox and email sender** 🟢

````text
Build step 3.1, "Outbox and email sender", from docs/platform/promptPlan.md.

Proof: invite a member and show the email in Mailpit.
Break on purpose, one at a time. A test must fail each time:
- send the same event twice
- send again after a crash between sending and saving
- accept a line break in the subject
````

**Step 3.2 · Summary email** 🟢

````text
Build step 3.2, "Summary email", from docs/platform/promptPlan.md.

Proof: show the email for each verdict in Mailpit, HTML and plain text, with screenshots.
Break on purpose, one at a time. A test must fail each time:
- send a newer version than the approved one
- wait forever for the PDF
````

**Step 3.3 · Reminders and changes** 🟢

````text
Build step 3.3, "Reminders and changes", from docs/platform/promptPlan.md.

Proof: run seven days with a fixed clock and print which email goes to whom and why.
Break on purpose, one at a time. A test must fail each time:
- send a reminder twice after a restart
- email a suspended tenant
````

**Gate 3** ✅

````text
Check Gate 3 in docs/platform/promptPlan.md. Do not build anything new.

1. Simulate a changed closing date and one week of events with a fixed clock.
2. For each line of the gate write: met, not met, or only Prince can confirm. Add the evidence for each.
3. List every step of this phase that I have not reviewed yet.
4. If one line is not met, say what must be fixed first. Do not propose to continue.
````

### Batch 13: Proposal

**Step 4.1 · Template library** 🟢

````text
Build step 4.1, "Template library", from docs/platform/promptPlan.md.

Proof: render all five starter templates with the invented company and send me the files, do not commit them.
Break on purpose, one at a time. A test must fail each time:
- let a template run code
- hide a missing value instead of [TO FILL]
````

**Step 4.2 · Tender forms** 🟢

Before you paste: Add 2 tenders with Word forms to the **Context** tab.

````text
Build step 4.2, "Tender forms", from docs/platform/promptPlan.md.

Proof: fill the forms and print filled blanks with their source, unclear blanks, and the text comparison.
Break on purpose, one at a time. A test must fail each time:
- change one word outside a blank
- change one byte of the BoQ file
````

**Step 4.3 · Technical write-up** 🟠

Before you paste: The AI key from 1.7 is still needed.

````text
Build step 4.3, "Technical write-up", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: tests with the fake model, then one live draft for the invented company. For each paragraph list its
sources. Tell me the cost first and wait for my OK.
Break on purpose, one at a time. A test must fail each time:
- accept an invented past client
- accept a price in the text
- accept a wrong turnover
````

**Step 4.4 · Proposal editor and approval** 🟢

````text
Build step 4.4, "Proposal editor and approval", from docs/platform/promptPlan.md.

Proof: in the browser: edit, compare two versions, ask for changes, approve. Screenshots.
Break on purpose, one at a time. A test must fail each time:
- approve with an open TO FILL item
- let two editors overwrite each other
- let a writer approve
````

**Step 4.5 · Export and checklist** 🟢

````text
Build step 4.5, "Export and checklist", from docs/platform/promptPlan.md.

Proof: export one approved pack and one draft. Send both ZIPs with the file list, do not commit them.
Break on purpose, one at a time. A test must fail each time:
- export a draft without the DRAFT mark
- change the BoQ file
````

**Gate 4** ✅

````text
Check Gate 4 in docs/platform/promptPlan.md. Do not build anything new.

1. Prepare 3 complete proposal packs for my tender expert.
2. For each line of the gate write: met, not met, or only Prince can confirm. Add the evidence for each.
3. List every step of this phase that I have not reviewed yet.
4. If one line is not met, say what must be fixed first. Do not propose to continue.
````

### Batch 14: Hardening and pilot

**Step 5.1 · Monitoring and cost limits** 🟢

````text
Build step 5.1, "Monitoring and cost limits", from docs/platform/promptPlan.md.

Proof: run one full flow and search all logs for document text, PAN, GSTIN, email and tokens. Show zero hits.
Break on purpose, one at a time. A test must fail each time:
- log one email address
- ignore the token limit
````

**Step 5.2 · Security hardening** 🟠

````text
Build step 5.2, "Security hardening", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: log in with a test authenticator code, use a recovery code, and end a support access early.
Break on purpose, one at a time. A test must fail each time:
- accept the same code twice
- use a support grant for another tenant
- say whether an email exists in the reset form
````

**Step 5.3 · Privacy** 🟠

Before you paste: Prepare the privacy text and the log retention time.

````text
Build step 5.3, "Privacy", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: delete tenant A and search the database, files, vectors and workflow schema for its IDs. Show zero hits,
and that tenant B is unchanged.
Break on purpose, one at a time. A test must fail each time:
- leave the vectors behind
- lose the progress of a deletion after a crash
````

**Step 5.4 · Deployment** 🔴

Before you paste: Choose the server and domain first. You enter all secrets yourself.

````text
Build step 5.4, "Deployment", from docs/platform/promptPlan.md.
Send me your plan first and wait for my OK.

Proof: start compose.prod.yaml in the sandbox with test values, run the smoke test, restore a backup into an
empty database and compare row counts.
Break on purpose, one at a time. A test must fail each time:
- let prod start with the owner role
- let prod start with a missing secret
Stop and ask me if: you need a real secret, address or domain.
````

**Gate 5** ✅

````text
Check Gate 5 in docs/platform/promptPlan.md. Do not build anything new.

1. Run the restore test again from an empty server.
2. For each line of the gate write: met, not met, or only Prince can confirm. Add the evidence for each.
3. List every step of this phase that I have not reviewed yet.
4. If one line is not met, say what must be fixed first. Do not propose to continue.
````

**Step 5.5 · Pilot** 🔴

Not a coding step. Follow the list in `promptPlan.md` with 3 to 5 vendors.

Steps 2.8, 2.9 and 3.4 are left out. Build them only if pilot vendors ask for them.

---

## Part 4. Prompts you will use again

**Where are we?**

````text
Read docs/platform/buildPlan.md, the merged pull requests and the open branches. Tell me in at most 10 lines: what is
merged, what is open, what is next, and what is blocked by me. If buildPlan.md is wrong, say what must change.
````

**Second opinion on a pull request.** Use it for every 🟠 and 🔴 step. It must run in a new thread.

````text
Start a new thread. Review the pull request of step <number> with the review prompt in docs/platform/promptPlan.md,
part A3. Do not change code. You did not write this code, so do not trust its report. Run the tests yourself, and
break the code in two places the author did not try.
````

**Changes after my review**

````text
Step <number>: change this in the same branch.
1. <what is wrong, with file and line>
Add a test that fails before the fix. Run all checks again. Tell me what changed in at most 5 lines.
````

**Thread is stuck**

````text
Stop changing code. Tell me: what works, what fails with the exact error, the two most likely causes with evidence,
what you tried, and one question for me.
````

**After a merge**

````text
Step <number> is merged. Update main, run all checks on it, and tell me if anything is different from the pull request.
Then wait for my next prompt.
````

---

## Good to know

- **Usage.** Projects use your plan faster than one chat, because each thread is a full session. Run one thread at a
  time, and start a new thread for each step.
- **Files.** Tenders, saved portal pages and label files go to the project's **Context** tab. Real company documents
  stay out completely. Use an invented company until the pilot.
- **Zoya.** The steps depend on each other, so two people on code will collide. Better work for her now: collect
  the 30 tenders and prepare the labels with the expert, save the portal pages, label the 200 item names, and test each
  merged step in the browser.
