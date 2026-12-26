# Tender platform

A multi-tenant tender platform for Indian vendors, built on the existing single-user RAG code in
`src/rfp`. Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Celery, Redis, Qdrant, PostgreSQL, React 18.

## Read first

- `docs/platform/buildPlan.md`: what is built, what is next, who is doing it
- `docs/platform/promptPlan.md`: the full task for each step, under the heading `### Step <number>`
- `docs/platform/architecture.md`: the specification. Read the sections the step names.

If code and specification disagree, stop and say so. Do not guess.

## Never

- Never take a tenant ID from a request body, query or header. It comes from the login session.
- Never write a query, file path, vector search or task that works without a tenant. Missing tenant = error.
- Never let an AI model calculate, compare numbers or dates, or decide a verdict.
- Never accept extracted tender data without an exact quote and a page or element ID.
- Never solve or bypass a CAPTCHA, handle a digital signature, or store a portal password.
- Never call live portals, live AI models or real email from a test.
- Never log document text, company data, tokens or personal data.
- Never skip, weaken or delete an existing test. Never add type: ignore or noqa to hide a real problem.
- Never edit an old Alembic migration. Add a new one with a working downgrade.
- Never put a secret in code, tests, docs or a pull request.

## Always

- Make the smallest change that completes the step. Do not refactor other code.
- Follow nearby code: typed functions, Pydantic models that extend `Contract`, short docstrings.
- Make every Celery task safe to run twice.
- Add new settings to `core/config.py` and `.env.example`.
- Put new tests in `tests/platform/`. Mark tests that need PostgreSQL with `pytest.mark.integration`.
- Add packages with `uv add`. Ask before adding one the step does not name.

## Check before you finish

```bash
uv sync --frozen
uv run --frozen ruff check src tests examples
uv run --frozen ruff format --check src tests examples
uv run --frozen mypy src/rfp
uv run --frozen pytest -q
```

If `webapp/` changed: `npm run build` and `npm test` inside `webapp/`.

Integration tests must run, not be skipped. In a cloud sandbox, start a throwaway server. It must use
passwords, because one test checks that an old password stops working:

```bash
PG=/usr/lib/postgresql/16/bin; D=/tmp/pgtest
install -d -o postgres $D && echo testpw > $D/pw && chown postgres $D/pw
su postgres -c "$PG/initdb -D $D/data -A scram-sha-256 -U rfp --pwfile=$D/pw"
su postgres -c "$PG/pg_ctl -D $D/data -o '-p 5546 -k $D' -l $D/log -w start"
export RFP_TEST_DATABASE_URL="postgresql+psycopg://rfp:testpw@127.0.0.1:5546/postgres"
```

Docker works in a cloud sandbox, but it is not running at first. Start `dockerd` as a background job and wait until
`docker info` answers. If a build has no network, read `~/.ccr/README.md` and build from a temporary copy. Never change
the project's `Dockerfile` or `compose.yaml` to suit the sandbox. Check a change to the stack with:

```bash
cp -n .env.example .env
docker compose up --build -d --wait
curl -s localhost:8000/health/ready
```

## Traps

- Do not add `__init__.py` to `tests/platform/`. It would hide Python's own `platform` module.
- `DATABASE_URL` is the restricted role `rfp_app`. `MIGRATION_DATABASE_URL` is the owner. PostgreSQL
  superusers ignore row-level security, so the app must never use the owner.
- A tenant setting made with `set_config(..., true)` lasts one transaction. It must be set again after a commit.
- A plain `ThreadPoolExecutor` does not copy context variables such as the current tenant.
- Evidence from HTML without an element ID is dropped by `agents/retrieval.py`.
- LangGraph runs a paused node again from its first line. Do nothing before `interrupt()`.
