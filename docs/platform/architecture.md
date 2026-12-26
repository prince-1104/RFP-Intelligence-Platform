# Tender Platform: Architecture

Version 1.0, 24 December 2026. Owner: Prince Prasad.

This file is the source of truth for the multi-tenant tender platform built on top of the
RFP Intelligence codebase. Build steps and Cursor prompts are in `promptPlan.md`, next to this
file. The older `docs/architecture.md` describes the existing single-user RAG system and stays valid
for that part.

**How to read it:** sections 1 to 4 explain the system. Sections 5 to 17 are the specification for
each part. Prompts point to sections by number, so do not renumber them.

| § | Section | § | Section |
| --- | --- | --- | --- |
| 1 | What we are building | 13 | Notifications |
| 2 | Rules that never change | 14 | Proposal |
| 3 | What exists today | 15 | API |
| 4 | System overview | 16 | Web app |
| 5 | Tenancy and isolation | 17 | AI model rules |
| 6 | Login and roles | 18 | Configuration |
| 7 | Data model | 19 | Deployment |
| 8 | Company profile | 20 | Monitoring, cost and limits |
| 9 | Document intake | 21 | Testing |
| 10 | Qualification | 22 | Security and privacy checklist |
| 11 | Workflow engine | 23 | Decisions and open questions |
| 12 | Tender search | | |

---

## 1. What we are building

A SaaS platform that helps Indian vendors find government tenders, check if they qualify, and prepare
the bid documents.

1. The **SuperAdmin** onboards vendor companies. Each company is one **tenant**.
2. The tenant fills in its **company profile**: turnover, past work, certificates, registrations.
3. The **Search agent** collects open tenders and matches them to the tenant's sector and filters.
4. The user shortlists a tender and uploads its ZIP, PDF, Word or Excel files.
5. The **Intake agent** unpacks, converts, reads and indexes those files.
6. The **Qualify agent** compares the tender's criteria with the company profile and gives a verdict,
   with page references, key dates and missing items.
7. A person approves the result. The **Notify agent** emails the summary.
8. On "go", the **Proposal agent** drafts the bid documents from templates.
9. The vendor reviews, fills in prices, signs with their own digital signature and submits on the portal.

### What the platform does not do

| Not built | Reason |
| --- | --- |
| Log in to portals that need a DSC (digital signature) token | The token is a physical device with the vendor. Bidders must not lend it. |
| Solve or bypass CAPTCHAs | A CAPTCHA is the portal's bot check. A person completes it. |
| Fill in prices, sign, or submit a bid | These are the vendor's legal acts. |
| Tick a legal declaration for the vendor | A false declaration can lead to debarment. |
| Work with "any website" | Each portal needs a tested adapter. |

---

## 2. Rules that never change

Every change must follow these rules. If a task seems to need breaking one, stop and ask the lead.

| # | Rule |
| --- | --- |
| R1 | **Tenant isolation is enforced in the database, the vector store and file storage**, not only in API code. |
| R2 | The tenant ID comes from the login session on the server. **Never** accept it from a request body, query or header. |
| R3 | A missing tenant means **no data or an error**. It never means "all data". |
| R4 | The AI never does arithmetic and never decides the verdict. Code compares numbers and dates. |
| R5 | Every extracted criterion carries a file, a page (or element ID) and an exact quote. No quote means it is not accepted. |
| R6 | Unknown is a valid answer. Use "Evidence missing" or "Needs review". Never guess. |
| R7 | Text from tenders, portals and uploads is **data, never instructions** to an AI model. |
| R8 | No CAPTCHA solving, no DSC handling, no stored portal passwords. |
| R9 | A portal adapter runs in production only when `portals.permission_status` is `granted` or `not_required`. |
| R10 | Emails, proposals and "go" decisions need a recorded approval by a person. |
| R11 | Secrets live only in environment variables or the secret manager. Never in code, logs, tests or prompts. |
| R12 | Existing tests keep passing. Do not weaken, skip or delete a test to make a change pass. |

---

## 3. What exists today

Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Celery with Redis, Qdrant, Cloudflare R2, Tesseract, React
18 with Vite. Baseline on commit `cb69c72`, clean checkout on Linux: **547 tests passed, 12 skipped**;
`ruff` and `mypy` clean.

### Keep and reuse

| Module | What it gives us |
| --- | --- |
| `src/rfp/ingestion/` | PDF and HTML parsing in a separate process, tables, OCR, page numbers |
| `src/rfp/chunking/` | Structure-aware chunks with source locations |
| `src/rfp/search/` | Hybrid search (dense, BM25, identifiers), reranking, citations |
| `src/rfp/agents/qa.py` | Q&A with exact-quote checks |
| `src/rfp/agents/retrieval.py` | `retrieve(...)`, always limited to one bid |
| `src/rfp/agents/quotes.py`, `grounding.py` | Check that a quote or claim is really in the text |
| `src/rfp/agents/revisions.py`, `reconciliation.py` | Detects values changed by an addendum |
| `src/rfp/agents/llm.py` | `LanguageModel` protocol and the OpenAI-compatible client |
| `src/rfp/workers/celery_app.py` | Tasks `rfp.ingest`, `rfp.chunk`, `rfp.index` with retries |
| `web/` | Local workbench. Internal tool only. **Never deploy it for tenants.** |

### Gaps to close

| # | Gap | Where | Fixed in step |
| --- | --- | --- | --- |
| G1 | No login, users or tenants | whole app | 0.4, 0.8, 0.9 |
| G2 | A search without bid IDs searches every bid | `search/service.py`, `build_filter` | 0.7 |
| G3 | Bid IDs are derived from the bid name, so two tenants using the same name would share a bid | `ingestion/discovery.py` | 0.6 |
| G4 | `bids.external_id` is unique across the whole system | `db/models.py` | 0.5 |
| G5 | Identical chunk text is one shared row for all bids | `chunking/engine.py`, `chunk_contents` | 0.6 |
| G6 | The app connects as the PostgreSQL superuser, which **ignores row-level security** | `compose.yaml` | 0.3a |
| G7 | Every SQL statement is limited to 2 seconds, because it reuses the health-check timeout | `db/session.py` | 0.3a |
| G8 | Production code accepts only R2 storage, so local development needs cloud credentials | `storage/`, `workers/`, `search/wiring.py` | 0.3b |
| G9 | Q&A works only in the CLI and the local workbench | `workbench/operations.py` | 0.15 |
| G10 | Only PDF and HTML files are accepted | `ingestion/discovery.py` | 1.2, 1.3 |
| G11 | Extraction has 20 fixed fields designed for US bids | `agents/schemas.py` | 1.7 |
| G12 | OCR and embeddings are English only | `Dockerfile`, settings | 1.5 |
| G13 | No CI pipeline | repo root | 0.2 |

---

## 4. System overview

```mermaid
flowchart TB
  subgraph Users
    SA[SuperAdmin]
    TU[Tenant users]
  end
  SA --> WEB
  TU --> WEB
  WEB[webapp: React] --> API[api: FastAPI<br/>login, roles, tenant context]
  API --> PG[(PostgreSQL<br/>row-level security)]
  API --> RD[(Redis queues)]
  API --> S3[(R2 file storage)]
  RD --> W1[worker: pipeline, workflow, notify]
  RD --> W2[converter: unzip, scan, Office to PDF]
  RD --> W3[browser: Playwright]
  W1 --> PG
  W1 --> QD[(Qdrant vectors)]
  W1 --> S3
  W1 --> LLM[AI model API]
  W1 --> MAIL[Mail provider]
  W2 --> S3
  W2 --> AV[ClamAV]
  W3 --> POR[Tender portals]
  W3 --> PG
```

### Services

| Service | Image | Job |
| --- | --- | --- |
| `api` | `Dockerfile` | HTTP API. No browsing, OCR, conversion or long AI calls inside a request, except Q&A. |
| `worker` | `Dockerfile` | Celery queues `pipeline`, `workflow`, `notify` |
| `converter` | `Dockerfile.converter` | Queue `convert`. LibreOffice and archive tools. No internet access, except the file storage host. |
| `browser` | `Dockerfile.browser` | Queue `browser`. Playwright. May reach only approved portal domains. |
| `beat` | `Dockerfile` | Celery schedule: portal runs, reminders, cleanup |
| `clamav` | `clamav/clamav` | Virus scanning. Needs internet access only for virus definition updates |
| `webapp` | `webapp/Dockerfile` | Static React files behind nginx, `/api` proxied to `api` |
| `postgres`, `redis`, `qdrant` | existing | Data, queues, vectors |
| `mailpit` | `axllent/mailpit` | Development only. Catches outgoing email. |

### New Python packages

```
src/rfp/
  core/errors.py       PlatformError(code, message, status)
  storage/factory.py   build_storage(settings): r2 or local
  tenancy/             tenant context, database session, bootstrap
  auth/                passwords, login sessions, permissions, invitations
  company/             company profile facts and documents
  intake/              uploads, archives, conversion, pipeline start
  qualify/             criteria, facts, rules, verdict, summary
  workflow/            LangGraph graph, runner, approvals
  portals/             adapter interface, gem, cppp, registry, matching
  notify/              email rendering, sending, reminders
  proposal/            templates, drafting, export
  services/            shared use cases, such as Q&A
  api/routes/          one router per area
tests/platform/        all new tests
webapp/                new tenant and SuperAdmin UI
```

Python package names stay under `rfp`. Do not rename the package.

### Words used in code

| Word | Meaning |
| --- | --- |
| Tenant | One vendor company |
| Tender | A public listing found on a portal. Shared by all tenants. Table `tenders`. |
| Bid | The existing table `bids`: one tenant's set of files for one tender. Tenant-owned. |
| Tender run | One tenant working on one tender, from shortlist to submission. Table `tender_runs`. |
| Criterion | One eligibility requirement found in the tender |
| Fact | One verified item in the company profile |
| Assessment | One qualification result for a tender run. A new check creates a new version. |

---

## 5. Tenancy and isolation

### 5.1 Two database roles

| Role | Used by | Rights |
| --- | --- | --- |
| `rfp` (owner) | Alembic migrations and one-off admin commands only | Creates tables |
| `rfp_app` | `api`, `worker`, `converter`, `browser`, `beat` | `NOSUPERUSER NOBYPASSRLS`. Reads and writes rows, no table changes. |

The Docker `POSTGRES_USER` is a superuser. **Superusers ignore row-level security**, so the app must
never connect with it. Settings: `DATABASE_URL` uses `rfp_app`; `MIGRATION_DATABASE_URL` uses `rfp`.

### 5.2 Row-level security

Every tenant-owned table has `tenant_id uuid NOT NULL` and this policy. It was tested on PostgreSQL.

```sql
ALTER TABLE bids ENABLE ROW LEVEL SECURITY;
ALTER TABLE bids FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON bids
  USING (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid)
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), '')::uuid);
```

With no tenant set, a query returns zero rows and an insert is refused.

### 5.3 Setting the tenant

`src/rfp/tenancy/context.py`. This pattern was tested with commits, connection reuse and FastAPI:

```python
current_tenant: ContextVar[uuid.UUID | None] = ContextVar("current_tenant", default=None)

@contextmanager
def tenant_scope(tenant_id: uuid.UUID) -> Iterator[None]:
    token = current_tenant.set(tenant_id)
    try:
        yield
    finally:
        current_tenant.reset(token)

@event.listens_for(Session, "after_begin")
def _bind_tenant(session, transaction, connection) -> None:
    if connection.dialect.name != "postgresql":
        return
    tenant = session.info.get("tenant_id") or current_tenant.get()
    connection.execute(
        text("SELECT set_config('app.tenant_id', :tenant, true)"),
        {"tenant": str(tenant) if tenant else ""},
    )
```

- The setting lasts for **one transaction**. The listener sets it again after every `commit()`.
- **API code** uses the `get_tenant_session` dependency, which creates
  `Session(engine, info={"tenant_id": principal.tenant_id})`.
- **Workers** wrap the task body in `with tenant_scope(tenant_id):`. Existing services that call
  `Session(engine)` then work without changes.
- A plain `ThreadPoolExecutor` **does not copy** the context. Do not open a database session inside one.
  If you must, run it with `contextvars.copy_context().run(...)`.

### 5.4 Which tables are tenant-owned

| Tenant-owned (row-level security) | Platform or shared (no row-level security) |
| --- | --- |
| `bids`, `documents`, `processing_jobs`, `chunk_generations`, `document_chunks`, `chunk_index_states`, `chunk_contents` | `tenants`, `users`, `memberships`, `auth_sessions`, `invitations`, `audit_log` |
| all company, intake, qualification, notification and proposal tables | `portals`, `portal_runs`, `tenders`, `tender_changes` |
| `saved_filters`, `tender_matches` | `embedding_cache_entries` (vectors by hash, no text) |
| | `job_documents`, `job_chunk_generations` (pairs of IDs only) |

Code for platform tables lives only in `auth/`, `tenancy/`, `portals/` and the admin routes. A test in
step 0.16 checks that every new table is on exactly one of these lists.

### 5.5 IDs, files and vectors

- **Bid IDs:** new bids use a random UUID. Document, job and chunk IDs derive from the bid ID, so they
  become tenant-specific too.
- **Chunk text:** `content_id = uuid5(document.bid_id, digest)`. This replaces the shared namespace. The
  existing test suite passes with this change.
- **File paths:** `tenants/{tenant_id}/...` for all private files. The server builds the path. Downloads
  use a presigned URL valid for 5 minutes, after a permission check.
- **Qdrant:** one collection. Every point has a `tenant_id` payload field, indexed with
  `KeywordIndexParams(type="keyword", is_tenant=True)`.
- **Search:** `SearchFilters.tenant_id` is required when `settings.search.require_tenant` is true. If it
  is missing, `build_filter` raises `tenant_scope_required`. The local CLI and workbench set
  `require_tenant=False` and stay on the developer's own machine.

### 5.6 Local tenant

Migration 0006 creates a tenant named "Local" with the fixed ID
`00000000-0000-4000-8000-000000000001` and gives it all existing rows. CLI commands use it by default.

---

## 6. Login and roles

### 6.1 Login sessions

- Passwords: `argon2-cffi`, minimum 12 characters.
- On login, create a random 32-byte token. Store only its SHA-256 hash in `auth_sessions`. Send the token
  in the cookie `tp_session`: `HttpOnly`, `Secure` (off only when `APP_ENV=dev`), `SameSite=Lax`, path `/`.
- Sessions end after 12 idle hours or 7 days. Logout revokes the row at once. We use database sessions
  and not JWTs so that access can be removed immediately.
- For `POST`, `PUT`, `PATCH` and `DELETE`: require the header `X-Requested-With: tender-platform`, and if
  `Origin` is present it must match `APP_BASE_URL`.
- Five failed logins in 15 minutes for one email or IP address locks login for 15 minutes (Redis).
- Login errors never say whether the email exists.
- The first SuperAdmin is created with `python -m rfp.cli create-platform-admin --email ...`. The command
  asks for the password in the terminal.

### 6.2 Roles

`users.is_platform_admin` marks a SuperAdmin. Tenant roles are stored in `memberships.role`.

| Permission | SuperAdmin | Tenant Admin | Bid Manager | Approver | Viewer |
| --- | --- | --- | --- | --- | --- |
| `tenant.manage` (create, suspend, invite first admin) | yes | | | | |
| `portal.manage` | yes | | | | |
| `users.manage` | | yes | | | |
| `company.write` | | yes | yes | | |
| `company.verify` | | yes | | yes | |
| `company.read` | | yes | yes | yes | yes |
| `tender.write` (filters, shortlist, upload, run checks) | | yes | yes | | |
| `tender.read` | | yes | yes | yes | yes |
| `assessment.approve` (go or no-go) | | yes | | yes | |
| `proposal.write` | | yes | yes | | |
| `proposal.approve` | | yes | | yes | |
| `email.manage` | | yes | | | |

A SuperAdmin has **no** tenant permission. Support access needs a time-limited grant from the Tenant Admin
(step 5.2), and every use is logged.

### 6.3 In code

```python
@router.post("/tender-runs/{run_id}/approve")
def approve(
    run_id: UUID,
    body: ApproveBody,
    principal: Annotated[Principal, Depends(require("assessment.approve"))],
    session: Annotated[Session, Depends(get_tenant_session)],
): ...
```

`Principal` holds `user_id`, `tenant_id`, `role` and `is_platform_admin`. A record in another tenant
returns **404**, not 403, so its existence is not revealed.

---

## 7. Data model

Tables use the existing `Record` mixin (`id`, `created_at`, `updated_at`, `status`) only when the
processing status fits. Otherwise define `id`, `created_at` and `updated_at` and a specific status enum.
Money is `Numeric(18, 2)` in rupees. Times are UTC in the database and shown in `Asia/Kolkata`.

```mermaid
erDiagram
  tenants ||--o{ memberships : has
  users ||--o{ memberships : has
  tenants ||--o{ company_facts : owns
  company_documents ||--o{ company_facts : proves
  portals ||--o{ tenders : lists
  tenders ||--o{ tender_matches : matched
  tenants ||--o{ tender_runs : works_on
  tenders ||--o{ tender_runs : for
  tender_runs ||--|| bids : files
  bids ||--o{ documents : contains
  tender_runs ||--o{ assessments : checked_by
  assessments ||--o{ assessment_items : has
  criteria ||--o{ assessment_items : evaluated
  tender_runs ||--o{ approvals : approved_by
  tender_runs ||--o{ proposals : drafts
  proposals ||--o{ proposal_versions : has
  tender_runs ||--o{ notifications : sends
```

### Migrations and tables

| Migration | Tables and main columns |
| --- | --- |
| `0005_platform_identity` | `tenants` (name, slug, status: active, suspended; plan) · `users` (email unique in lower case, password_hash, full_name, is_platform_admin, status) · `memberships` (tenant_id, user_id, role; unique pair) · `auth_sessions` (token_hash unique, user_id, active_tenant_id, expires_at, last_seen_at, revoked_at) · `invitations` (tenant_id, email, role, token_hash, expires_at, accepted_at) · `audit_log` (tenant_id nullable, user_id, action, object_type, object_id, details JSON without secrets, created_at) |
| `0006_tenant_isolation` | `tenant_id` and policies on the seven existing tables in §5.4; `external_id` unique per tenant; "Local" tenant |
| `0007_company_profile` | `company_documents` (kind, object_key, sha256, filename, expires_on) · `company_facts` (kind, data JSON, document_id, verified_by, verified_at, expires_on, superseded_by) |
| `0008_intake` | `tender_runs` (bid_id, title, reference, closing_at, estimated_value, state, state_reason) · `uploads` (tender_run_id, object_key, filename, size, sha256, scan_status, state, error_code) · new `documents` columns: original_object_key, original_filename, converted_from |
| `0009_qualification` | `criteria` · `assessments` (tender_run_id, version, verdict, coverage JSON, summary JSON, evaluated_for date) · `assessment_items` (criterion_id, result, reason_code, tender_value, company_value, fact_ids) · `approvals` (tender_run_id, kind, subject_id, decision, user_id, note, data JSON) · `llm_usage` (tenant_id, purpose, model, input_tokens, output_tokens, latency_ms) |
| `0010_discovery` | `portals` (key, name, base_url, adapter, method, permission_status, enabled, schedule) · `portal_runs` (portal_id, state, pages, seen, new, changed, error_code) · `tenders` (portal_id, external_id, title, buyer, category, sector_tags, published_at, closing_at, opening_at, value, portal_url, content_hash, last_seen_at; unique portal and external_id) · `tender_changes` (tender_id, field, old, new, detected_at) · `saved_filters` · `tender_matches` (tender_id, filter_id, score, reasons, state) · `tender_runs.tender_id` |
| `0011_notifications` | `notifications` (tender_run_id, kind, recipient, subject, payload JSON, idempotency_key unique, state, attempts, provider_message_id, sent_at) · `email_connections` (provider, address, encrypted_token, scopes, revoked_at) |
| `0012_proposals` | `templates` (tenant_id, kind, name, object_key, version, placeholders JSON) · `proposals` (tender_run_id, state) · `proposal_versions` (number, content JSON, object_key, created_by, missing JSON) · `checklist_items` (tender_run_id, label, required, document, done_by, done_at) |
| `0013_operations` | `usage_counters` · `support_grants` · `data_requests` |

`audit_log`: the app role may insert and read rows, but not update or delete them.

---

## 8. Company profile

The Qualify agent compares tenders with **verified facts**, not with uploaded files. Numbers are never
looked up with RAG.

| Fact kind | Data |
| --- | --- |
| `legal_identity` | legal_name, constitution, incorporation_date, pan, gstin, cin, address |
| `registration` | type (udyam, startup_india, epfo, esic, other), number, valid_until |
| `financial_year` | fy ("2025-26"), turnover_inr, net_worth_inr, audited (true or false) |
| `past_project` | client, client_type (government, psu, private), title, scope, value_inr, start_date, completion_date, completed, certificate_available |
| `certificate` | name, standard, number, issuer, scope, valid_from, valid_until |
| `oem_authorisation` | oem, products, valid_until |
| `declaration` | type (not_blacklisted, local_content, no_litigation), value, declared_on |
| `signatory` | name, designation, dsc_expiry_date |

Rules:

- One Pydantic model per kind in `company/schemas.py`. Reject unknown fields.
- A fact is **verified** only when a user with `company.verify` confirms it against a document. Editing
  a verified fact creates a new unverified version and keeps the old one.
- An unverified fact counts as "Evidence missing" in a check.
- Certificates have an expiry reminder 60, 30 and 7 days before the date.
- Validate the format of PAN, GSTIN and CIN. Never write them to logs.
- Never store a DSC key, DSC PIN or portal password.

---

## 9. Document intake

```mermaid
sequenceDiagram
  participant U as User
  participant A as api
  participant C as converter
  participant W as worker
  U->>A: Upload ZIP, PDF, Word or Excel
  A->>A: Check type and size, store in quarantine
  A->>C: rfp.intake.prepare(upload_id, tenant_id)
  C->>C: Virus scan, unpack, convert
  C->>A: Create document rows
  C->>W: rfp.ingest, then rfp.chunk, then rfp.index
  W->>W: Parse, OCR, chunk, embed
  W->>W: Tender run is indexed, start workflow
```

### 9.1 Limits

| Limit | Value |
| --- | --- |
| Upload size | 500 MB |
| Files inside one upload | 500 |
| Total unpacked size | 1 GB, and at most 100 times the packed size |
| Nested archives | 2 levels |
| One file for parsing | 50 MB, 500 pages (existing limits) |
| Accepted types | pdf, html, htm, zip, rar, 7z, doc, docx, odt, xls, xlsx, ods, jpg, jpeg, png, tif, tiff |

Other files, such as CAD drawings, are kept and listed as "stored, not read". Check the real file type
from its first bytes, not only the extension. Reject absolute paths, `..` and links inside archives.

### 9.2 Conversion

| Input | Output | Citation shown to the user |
| --- | --- | --- |
| doc, docx, odt | PDF with LibreOffice headless | "NIT.docx, page 3 of the converted PDF" |
| xls, xlsx, ods | HTML, one `<table>` for every 40 rows | "BOQ.xlsx, sheet Price, rows 41 to 80" |
| images | PDF, then OCR | "scan01.jpg, page 1" |

The HTML must follow this pattern. The existing parser keeps the ID of the `<table>` element. Evidence
from HTML **without an ID is silently dropped** by `agents/retrieval.py`.

```html
<h2 id="s1">Sheet: Price</h2>
<table id="s1-r1-r40"> ... </table>
```

Repeat the header row in each table. Always keep the original file. The vendor needs the unchanged BoQ
file for submission.

### 9.3 Orchestration

- Task signatures become `(job_id, tenant_id)`. The finish of each stage queues the next one.
- Every task is safe to run twice. It checks the stored state first.
- `tender_runs.state` shows progress to the user (§11.1).
- When files are added later, re-index only the new files, then start a new assessment version.
- **Corrigendum files** are amendments. They map to the existing `addendum` document type. Extend the
  name and text patterns with "corrigendum", "amendment" and "extension of due date".

### 9.4 Hindi

Install `tesseract-ocr-hin`. Set `OCR_LANGUAGE=eng+hin`. The current embedding model is English only. Step
1.5 measures a multilingual model against it on real tenders before any switch, because a switch means
re-indexing everything.

---

## 10. Qualification

Four stages. Only stages 1 and part of 2 use AI.

```mermaid
flowchart LR
  T[Indexed tender] --> E[1. Extract criteria<br/>AI + quote check]
  E --> M[2. Match company facts<br/>code, AI only for similar work]
  P[Verified company facts] --> M
  M --> R[3. Apply rules<br/>code only]
  R --> V[4. Verdict and summary<br/>code decides, AI words the text]
```

### 10.1 Criterion

```python
class Criterion(Contract):
    kind: CriterionKind
    mandatory: bool
    label: str
    quote: str                    # exact text from the tender
    source: OutputSource          # file and page, or element ID
    requirement: Requirement      # typed, chosen by kind
    relaxation: str | None        # exact clause for MSE or startup relaxation
    status: Literal["extracted", "needs_review", "not_found"]
```

| Kind | Requirement fields |
| --- | --- |
| `turnover` | min_amount, years, basis: average or each_year |
| `net_worth` | min_amount, or positive_only |
| `similar_work` | options: list of count and min_value (or percent of estimate), lookback_years, description |
| `experience_years` | min_years, field |
| `certificate`, `licence` | name, must_be_valid_on: bid_closing or award |
| `registration` | name |
| `oem_authorisation` | product, form_required |
| `local_content` | min_percent, class |
| `declaration` | text, form_reference |
| `emd`, `tender_fee` | amount, forms accepted, exemption clause |
| `document_required` | document name, form_reference |
| `other` | text. Always goes to a person. |

Also extract the **key facts**: tender number, buyer, closing, opening and pre-bid dates, bid validity,
delivery or completion period, payment terms, penalties, performance security, estimated value.

### 10.2 Extraction method

1. For each kind, run several queries with `agents.retrieval.retrieve(...)`. Include Indian terms, such as
   "pre-qualification criteria", "similar nature of work", "EMD", "bid security", "turnover certificate".
2. Ask the model for JSON. Amounts and dates come back as **exact text**, never as numbers.
3. Reject an item if `agents.quotes.locate(...)` cannot find its quote in the cited passage. Retry once.
4. Parse amounts and dates in code (`qualify/parse.py`). If parsing fails, set `needs_review`.
5. Apply amendments. A corrigendum value wins only when its text says what it replaces. Otherwise mark a
   conflict as `needs_review`.
6. Write a **coverage record** for each expected kind: found, or not found with the queries used.

### 10.3 Number parsing

| Text | Value |
| --- | --- |
| `Rs. 2.00 Crore`, `₹2 Cr` | 20000000.00 |
| `₹80 lakh`, `Rs 80.00 Lacs` | 8000000.00 |
| `1,25,00,000` | 12500000.00 |
| `Rs 40,000/-` | 40000.00 |
| `Rupees Fifty Lakh only` | 5000000.00 |
| `Rs. 2,00,000 (Rupees Twenty Lakh)` | needs review: figures and words differ |

Financial years run from April to March. "Last three financial years" for a bid closing on 6 January 2027
means 2023-24, 2024-25 and 2025-26, unless the tender names other years.

### 10.4 Rules

Each rule is a pure function: `(criterion, facts, bid_closing_date) -> ItemResult`. No database, network or
AI calls. Results: `met`, `not_met`, `evidence_missing`, `needs_review`.

| Situation | Result |
| --- | --- |
| Average turnover needs 3 years; verified 2.4, 2.6 and 2.8 crore; required 2.0 crore | `met` |
| Same, but only 2 years are verified | `evidence_missing` |
| Similar work: 1 order of 80 lakh **or** 2 of 50 lakh; company has 62 lakh and 55 lakh | `met` by the second option |
| Similar work: only 1 order of 80 lakh accepted; company's largest is 62 lakh | `not_met` |
| Certificate valid today but expires before bid closing | `evidence_missing`, reason `expires_before_closing` |
| Below the limit, but the tender has an MSE relaxation and the company has a valid Udyam number | `needs_review`, reason `relaxation_may_apply` |
| The criterion has status `needs_review` | `needs_review` |

"Is this past project similar to the required work?" is the only AI judgement. The model gets the clause
and one project, and returns yes, no or unsure with a reason. "Unsure" becomes `needs_review`. The user
sees the reason and can change the answer.

### 10.5 Verdict

Check in this order. The first match wins. Look only at mandatory criteria.

| Order | Condition | Verdict | Shown as |
| --- | --- | --- | --- |
| 1 | Any `not_met` | `not_qualified` | Not qualified |
| 2 | Any `needs_review`, or coverage is incomplete | `needs_review` | Needs review |
| 3 | Any `evidence_missing` | `conditional` | Qualified if gaps are closed |
| 4 | Everything `met` | `qualified` | Qualified |

Coverage is complete when turnover, similar work, EMD and closing date each have a found value or a clear
"not stated", and every retrieved eligibility section produced at least one criterion.

**A false "Qualified" is the worst failure of this product.** When in doubt, the verdict is "Needs review".

### 10.6 Summary

JSON first, then rendered for screen, PDF and email: verdict and reason, evidence table with page links,
timeline, money needed (EMD, fee, security), documents ready, documents missing, risks. The AI may word the
short overview. Every number and date in it must match a stored value, or the text is rejected.

---

## 11. Workflow engine

LangGraph (`langgraph` 1.3, `langgraph-checkpoint-postgres` 3.3) runs the part that starts after indexing.
A tender stays open for days and waits for people, so its state must survive restarts. Pause and resume
across processes was tested with the restricted database role.

The existing `agents/orchestrator.py` stays as it is.

### 11.1 States of a tender run

```mermaid
stateDiagram-v2
  [*] --> shortlisted
  shortlisted --> processing: files uploaded
  processing --> indexed
  processing --> failed
  failed --> processing: retry
  indexed --> assessing
  assessing --> awaiting_decision
  awaiting_decision --> assessing: rerun
  awaiting_decision --> no_go
  awaiting_decision --> drafting: go
  drafting --> awaiting_review
  awaiting_review --> drafting: changes asked
  awaiting_review --> ready: approved
  ready --> submitted: user confirms
  no_go --> [*]
  submitted --> [*]
```

One function, `workflow/states.py: transition(run, new_state, reason)`, changes the state. It rejects any
arrow that is not in this diagram and writes to `audit_log`.

### 11.2 Graph

```
extract_criteria → match_facts → decide → write_summary
  → await_decision (pause)
      rerun  → extract_criteria
      no_go  → notify → END
      go     → notify → draft_proposal → await_review (pause)
                            changes → draft_proposal
                            approve → finalize → END
```

```python
class RunState(TypedDict, total=False):
    tenant_id: str
    tender_run_id: str
    assessment_id: str
    decision: str
    proposal_id: str
```

### 11.3 Rules

- **State holds IDs only.** The checkpoint tables have no row-level security, so tender text, company
  data and AI output must never go into the state.
- `thread_id` is the tender run ID.
- Checkpoint tables live in the schema `workflow`. The owner role creates them with the CLI command
  `init-workflow-schema`, run by the `migrate` service. The app role only reads and writes rows.
- When a paused node resumes, LangGraph **runs that node again from its first line**. A node that calls
  `interrupt()` must do nothing else before it.
- Each node opens `tenant_scope(...)` itself and is safe to run twice.
- Approvals: the API writes an `approvals` row, then queues `rfp.workflow.resume(run_id, tenant_id,
  approval_id)`. The node loads the approval by ID and checks that it belongs to this run.
- A PostgreSQL advisory lock per tender run stops two workers from running the same graph.

---

## 12. Tender search

### 12.1 What the portals allow

Checked in a live browser on **24 December 2026**. Portals change without notice. CPPP had just been
rebuilt, and its older list addresses returned 404.

| Portal | Public list | CAPTCHA | Notes |
| --- | --- | --- | --- |
| **GeM** `https://bidplus.gem.gov.in/all-bids` | Yes, 49,142 records, 10 per page | None seen on the list | Bid number, full item name, quantity, department, start and end time, link to the bid PDF |
| **CPPP** `https://eprocure.gov.in/cppp/#/activeTenders` | Yes: 305 central, 12 state, 34,420 GeM bids | Not for the list. **Needed** for search and to open a tender | The GeM tab shows no item name, so it cannot be used for sector matching |
| **GePNIC** sites, such as `https://etenders.gov.in/eprocure/app` | Empty until a CAPTCHA is solved | **Needed** | Used by CPSEs and most states. Direct links return "session expired" |

**Permission comes first.** GeM's website policy says its content may not be reproduced without written
permission from GeM SPV. CPPP's terms allow reproduction after permission from the department concerned.
Showing portal data to paying tenants is likely reproduction. So:

- The lead writes to GeM and NIC and asks a lawyer. This is not a coding task.
- Until permission is granted, develop against saved pages, and tenants use manual upload.
- `portals.permission_status` is `pending`, `granted`, `denied` or `not_required`. The scheduler refuses to
  run `pending` and `denied` portals in production (rule R9).
- The other option is a licensed tender data feed. It uses the same adapter interface.

### 12.2 Methods

| Method | Used when | How |
| --- | --- | --- |
| `public_list` | The list opens without a CAPTCHA | Scheduled adapter reads the list |
| `feed` | We buy or are given a data feed | Scheduled adapter calls the API |
| `assisted` | The portal needs a CAPTCHA or a password | The vendor completes it in a live window. The agent only reads the result pages |
| `manual` | Everything else, including DSC login | The vendor searches, downloads and uploads |

### 12.3 Adapter interface

```python
class TenderListing(Contract):
    external_id: str
    title: str
    buyer: str
    category: str | None = None
    quantity: str | None = None
    value_inr: Decimal | None = None
    published_at: datetime | None = None
    closing_at: datetime
    opening_at: datetime | None = None
    portal_url: str
    document_url: str | None = None

class PortalAdapter(Protocol):
    key: str
    allowed_domains: frozenset[str]
    def listings(self, page: Page, since: datetime | None) -> Iterator[TenderListing]: ...
```

Tool: **Playwright for Python**. If one old portal needs Internet Explorer mode, only that adapter may use
Selenium. Parsing is a separate pure function, `parse_list(html: str) -> list[TenderListing]`, so tests run
on saved pages without a network.

### 12.4 Page facts for the adapters

**GeM** (one `div.card` per bid):

| Data | Where |
| --- | --- |
| Bid number and document link | `a.bid_no_hover[href^="showbidDocument/"]` |
| Reverse auction number, if any | `a.bid_no_hover[href*="showradocumentPdf"]` |
| Full item name | attribute `data-content` on the "Items" link. The visible text is cut short |
| Dates | `span.start_date`, `span.end_date`, format `23-12-2026 11:00 AM`, Indian time |

**CPPP** is a single-page app. The table is empty at first and "Total Count" shows 0 for several seconds.
Wait for a real row. Rows are `table tbody tr`; the title link is `a.table-Link-Url`. The title cell joins
title, reference number and tender ID with "/". A title can also contain "/", so split from the right and
keep the whole text too. Clicking the title opens a CAPTCHA page. **Do not click it.** Show the tender ID
and the portal address to the user.

### 12.5 Running

- Only one run per portal at a time. One page every 5 seconds. Night hours only.
- 49,142 GeM records are about 4,900 pages, or nearly 7 hours at that rate. So do a full read rarely.
  Each day, sort by newest first and stop after 3 pages with no new or changed bids.
- If the site returns 403, 429 or a CAPTCHA: stop the run, set `error_code`, alert the team. Never retry
  around it, rotate IP addresses or hide the browser identity.
- Save with an upsert on portal and external ID. If a hash of the main fields changed, write a
  `tender_changes` row. A changed closing date alerts every tenant working on that tender.
- **Health check:** if a run finds 50% fewer rows than the average of the last 7 runs, or a required field
  is empty in more than 5% of rows, mark the run `suspect` and do not mark tenders as closed.
- The UI shows "Last updated" for each portal.

### 12.6 Sector matching

1. A `sectors.yaml` file lists each sector with keywords, exclusions and a short description.
2. A keyword match gives a tag. If there is none, compare embeddings of the item name and the sector
   descriptions, using a measured threshold.
3. A saved filter checks sector, keywords, state, value range and minimum days left. Each match stores its
   reasons, for example "keyword: oximeter".
4. Users can mark a match as wrong. Use those marks to improve `sectors.yaml`.

---

## 13. Notifications

- **Outbox pattern:** write a `notifications` row in the same transaction as the event. A worker sends it.
- `idempotency_key` = tenant, kind, run, version and recipient. The same email is never sent twice.
- Provider interface `EmailSender.send(message)`. First: SMTP with our own domain. Local: Mailpit.
- Later (step 3.4): Gmail with only the `gmail.send` permission, and Microsoft 365. Store tokens encrypted.
- Recipients are members of the tenant or addresses approved by the Tenant Admin.
- Kinds: `assessment_summary`, `closing_reminder` (7, 3 and 1 days before), `tender_changed`,
  `certificate_expiring`, `approval_needed`, `invitation`.
- Emails link to the platform. The PDF summary is attached. Tender files are not attached.
- MCP is not used here. Sending a fixed email is a normal function call.

---

## 14. Proposal

- **Templates** are `.docx` files filled with `docxtpl`. Placeholders are listed and checked on upload.
- **Values** come from verified facts and stored tender data. A missing value becomes a visible
  `[TO FILL: ...]` and an entry in the missing list. The AI never fills it.
- **AI writes only** the technical write-up: understanding of the scope, method, project plan. Each
  paragraph lists the tender pages or facts it used.
- **Never written by the platform:** prices, signatures, declaration answers, invented past projects or staff.
- Tender forms in Word format keep their original wording. Only the blanks are filled.
- The BoQ or price file is copied unchanged with its original name. Changing it can get a bid rejected.
- **Versions:** every save creates a new version. Approval locks one version.
- **Export:** a ZIP with numbered files in portal upload order, plus a checklist.
- An export is blocked while `[TO FILL` remains, except as a file marked "DRAFT".

---

## 15. API

Base path `/api/v1`. JSON. Errors keep the existing format:

```json
{"error": {"code": "tender_run_not_ready", "message": "Files are still being processed", "request_id": "..."}}
```

Raise `PlatformError(code, message, status)`. Lists use `limit` (at most 100) and `cursor`.

| Area | Routes |
| --- | --- |
| Auth | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me`, `POST /auth/switch-tenant`, `POST /auth/accept-invitation` |
| Admin | `GET, POST /admin/tenants`, `PATCH /admin/tenants/{id}`, `POST /admin/tenants/{id}/invitations`, `GET, PATCH /admin/portals`, `GET /admin/portal-runs` |
| Members | `GET /members`, `POST /members/invitations`, `PATCH, DELETE /members/{id}` |
| Company | `GET, POST /company/facts`, `PUT /company/facts/{id}`, `POST /company/facts/{id}/verify`, `GET, POST /company/documents`, `GET /company/completeness` |
| Tenders | `GET /tenders`, `GET, POST /filters`, `PUT, DELETE /filters/{id}`, `POST /tenders/{id}/shortlist`, `POST /matches/{id}/feedback` |
| Runs | `GET, POST /tender-runs`, `GET /tender-runs/{id}`, `POST /tender-runs/{id}/uploads`, `GET /tender-runs/{id}/documents`, `POST /tender-runs/{id}/ask` |
| Assessment | `GET /tender-runs/{id}/assessments`, `POST /tender-runs/{id}/assessments`, `PATCH /assessment-items/{id}`, `POST /tender-runs/{id}/decision` |
| Proposal | `GET, POST /tender-runs/{id}/proposal`, `POST /proposals/{id}/versions`, `POST /proposals/{id}/review`, `POST /proposals/{id}/export` |
| Templates | `GET, POST /templates` |
| Notifications | `GET /tender-runs/{id}/notifications`, `GET, POST, DELETE /email-connections` |

The existing `/search`, `/index`, `/jobs`, `/documents` and `/chunk-generations` routes stay, but need a login
and work only within the tenant. `/index/status` becomes SuperAdmin only.

---

## 16. Web app

New folder `webapp/`: React 18, TypeScript strict, Vite, React Router, TanStack Query, Vitest. It does not
import from `web/`. In development, Vite runs on port 5173 and proxies `/api` to port 8000, so the login
cookie works.

| Path | Screen | Role |
| --- | --- | --- |
| `/login`, `/invite/:token` | Login, accept invitation | all |
| `/admin/tenants`, `/admin/portals` | SuperAdmin console | SuperAdmin |
| `/` | Dashboard: closing soon, waiting for me, new matches | tenant |
| `/tenders` | Tender list with filters and "last updated" | tenant |
| `/runs`, `/runs/:id` | Tender workspace: Files, Summary, Evidence, Ask, Proposal, History | tenant |
| `/company` | Company profile, completeness, expiring items | tenant |
| `/settings/members`, `/settings/email` | Team and email | Tenant Admin |

- The Summary tab shows the verdict first, then reasons, then gaps. Each evidence row opens its source page.
- Always show verdict as words and an icon, not colour alone.
- Hide actions the role cannot use. The API still checks them.
- Show loading, empty and error states on every screen.
- Text on every verdict: "This is a decision aid. Check the tender document before you bid."

---

## 17. AI model rules

- Call models only through the `LanguageModel` protocol in `agents/llm.py`. Tests use a fake model.
- Put tender text inside clear markers, and tell the model it is untrusted data.
- Ask for JSON, validate with Pydantic, retry once, then fail with a clear status.
- Record every call in `llm_usage`. Stop new AI work when the tenant's daily limit is reached.
- Do not log prompts or answers in production. Store only IDs, token counts and error codes.
- Send only the text needed. Do not send PAN, GSTIN or personal data unless the step needs it.
- Model, prompt version and temperature are saved with each assessment. Change a prompt only together
  with a run of the test set (§21).

---

## 18. Configuration

New settings in `core/config.py`. Add each one to `.env.example` with a safe example value.

| Setting | Example | Purpose |
| --- | --- | --- |
| `APP_ENV` | `dev` | `dev`, `test` or `prod` |
| `APP_BASE_URL` | `http://localhost:5173` | Links and origin check |
| `DATABASE_URL` | `postgresql+psycopg://rfp_app:...@postgres:5432/rfp` | App role |
| `MIGRATION_DATABASE_URL` | `postgresql+psycopg://rfp:...@postgres:5432/rfp` | Owner role, migrations only |
| `DB_STATEMENT_TIMEOUT_SECONDS` | `15` | Separate from the health-check timeout |
| `STORAGE_BACKEND` | `local` | `r2` or `local`. `local` is refused when `APP_ENV=prod` |
| `LOCAL_STORAGE_DIR` | `/data/storage` | Development only |
| `SEARCH__REQUIRE_TENANT` | `true` | §5.5 |
| `OCR_LANGUAGE` | `eng+hin` | §9.4 |
| `CLAMAV_HOST`, `CLAMAV_PORT` | `clamav`, `3310` | Virus scan |
| `LLM_DAILY_TOKEN_LIMIT` | `2000000` | Per tenant |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM` | `mailpit`, `1025` | Email |
| `TOKEN_ENCRYPTION_KEY` | none | Encrypts email tokens |

When `APP_ENV=prod`, the app refuses to start with example passwords, `STORAGE_BACKEND=local`, a non-HTTPS
base URL, or a database role that is a superuser or can bypass row-level security.

---

## 19. Deployment

- **Development:** Docker Compose on the developer's machine. Celery workers run in Linux containers, also on
  Windows.
- **Pilot:** one Linux server with Docker Compose behind a TLS proxy, managed backups, R2 for files.
- **Later:** separate database server, then more workers per queue. Browser and converter workers scale
  separately.
- Images are built in CI and tagged with the commit. The `migrate` service runs before `api` and `worker`.
- Migrations must work with the previous app version: add columns first, remove them in a later release.
- Backups: PostgreSQL daily plus continuous WAL archiving, R2 versioning. Qdrant can be rebuilt from
  PostgreSQL and R2. Test a restore before the pilot.

---

## 20. Monitoring, cost and limits

- JSON logs with `request_id`, `tenant_id`, `tender_run_id` and `task`. No document text, names or numbers.
- Metrics: queue length, task time and failures, OCR pages, AI tokens per tenant, portal run health, email
  failures.
- Alerts: portal run failed or suspect, queue older than 15 minutes, email failure above 5%, any
  cross-tenant test failure.
- Fair use: at most 3 running pipeline jobs per tenant, so one large upload does not block others.
- Targets for the pilot: normal API reads under 500 ms, a 100-page digital PDF ready in 10 minutes.
  These are goals to measure, not measured results.

---

## 21. Testing

| Type | What | Where |
| --- | --- | --- |
| Unit | Parsers, rules, verdict, permissions, adapters on saved pages | `tests/platform/` |
| Database | Row-level security and migrations on **real PostgreSQL**. SQLite cannot test these. | marker `integration`, `RFP_TEST_DATABASE_URL` |
| Isolation | Two tenants. Every list, read, write, file and search route is tried across tenants | `tests/platform/test_isolation.py` |
| Workflow | Pause, restart, resume, double approval, retry | `tests/platform/test_workflow.py` |
| Accuracy | 30 real tenders with criteria marked by a tender expert | `evaluation/tenders/` |
| Web | Components and API client with Vitest | `webapp/` |

Tests never call live portals, live AI models or send real email.

### Accuracy gate for Phase 1

| Measure | Target |
| --- | --- |
| Mandatory criteria found | at least 95% |
| Amounts and dates correct, for criteria found | at least 98% |
| Page reference correct | at least 95% |
| False "Qualified" verdicts | **0** |

The current extractor completed 10 to 13 of 20 fields per bid on two US bids. Treat the 95% target as hard
work, not as given.

---

## 22. Security and privacy checklist

- [ ] App database role cannot bypass row-level security. Checked at startup.
- [ ] Isolation tests run on every pull request.
- [ ] Uploads scanned, limited in size and never executed. Converter can reach only file storage.
- [ ] Browser worker reaches approved domains only.
- [ ] No secrets in the repository. Secret scan runs in CI.
- [ ] Two-factor login for SuperAdmins before the pilot.
- [ ] Rate limits on login, upload and Q&A.
- [ ] Security headers and a strict content security policy on the web app.
- [ ] Audit log for logins, role changes, fact verification, approvals, exports and support access.
- [ ] Privacy notice, data export and deletion. The main duties of India's DPDP Rules apply from
      13 May 2027. Ask a lawyer to confirm what applies to us.
- [ ] Contract with tenants: decision aid only, the vendor is responsible for the bid.

---

## 23. Decisions and open questions

### Decided

| Decision | Reason |
| --- | --- |
| One database with row-level security, not one database per tenant | Simple to run for the pilot. A large customer can get a separate installation later |
| Database sessions, not JWT | Access can be removed at once |
| LangGraph for the long workflow only | Needs pause and resume. The existing extraction code works without it |
| Playwright, not Selenium | Better waiting, isolated sessions, downloads and traces. Selenium only for an IE-mode portal |
| Company numbers in tables, not RAG | A turnover figure must be exact |
| Office files converted to PDF or HTML | Reuses the tested parser and keeps page references |
| New `webapp/` folder | The existing `web/` is a local tool without login |
| Qualify before Search | It works with uploads, needs no portal permission and is the hardest part |

### Open: the lead decides

- [ ] Written permission from GeM and NIC, or a licensed feed
- [ ] First sector. Suggested: medical supplies
- [ ] The tender expert who marks the 30 test tenders
- [ ] AI provider, data processing terms and the region where data is processed
- [ ] Hosting provider and region
