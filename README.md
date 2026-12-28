# Family Tree

[![ci](https://github.com/aluppol/family-tree/actions/workflows/ci.yml/badge.svg?branch=dev)](https://github.com/aluppol/family-tree/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-2f6f5e.svg)](LICENSE)

A genealogy application for keeping a large extended family straight — React and Vite on the front, a Django API and Postgres behind it.

Most of us know almost nothing about our great-great-grandparents. Family Tree keeps who they were — names, dates that are often only "about 1765", places, a short story and a portrait — and draws the lines between generations: parents (birth, adoptive, foster), marriages over time, a 3D time tower of the whole family and a pan-and-zoom chart of ancestors and descendants. Files move in and out as GEDCOM, the format every genealogy program speaks.

![Nicholas II and his family in the cards view](docs/screenshots/chart.png)

| A profile with relatives | Dark theme | On a phone |
|---|---|---|
| ![Nicholas II's profile with his parents, wife and children](docs/screenshots/profile.png) | ![The cards view in the dark theme](docs/screenshots/chart-dark.png) | ![A profile at 390 px wide](docs/screenshots/mobile.png) |

**Live demo:** https://familytree.luppol.com — choose **Continue as guest** on the luppol.com sign-in page for your own copy of the demo family, reset every night. To run it on your machine instead, see Quick start below.

The demo family is real: the rulers of Russia, 114 people. The Moscow Rurikids from Ivan I Kalita and the Romanovs from Andrei Kobyla meet at the marriage of Ivan IV to Anastasia Romanovna in 1547 and run down to Nicholas II, the last Emperor, and his children. Every date comes from published sources, listed person by person in [docs/demo-family-sources.md](docs/demo-family-sources.md), whose rule is to give the day only where two independent sources agree.

## Features

| | What you can do | Proved by |
|---|---|---|
| People | Add, edit and delete people with given names, surname, sex, birth and death (date and place) and a biography; search by any part of a name | `backend/tests/api/test_people.py`, `frontend/src/features/person-form`, `frontend/e2e` |
| Genealogical dates | Exact, month and year, year only, about, calculated, estimated, before, after, between — stored as written, never shifted by time zones | `backend/tests/domain/test_dates.py`, `test_date_notation.py`, `backend/tests/api/test_people.py` |
| Parents and children | Link birth, adoptive, foster and other parents; pick them from a search that already leaves out the person, their descendants and existing parents, or add a new person right in the dialog | `backend/tests/api/test_kinship.py`, `test_new_relatives.py` |
| Spouses | Marriages with the wedding's date and place and, if the marriage ended, the reason (divorce, annulment or separation) and its date; remarriage of the same couple; a new spouse can be added right in the dialog | `backend/tests/api/test_kinship.py`, `test_new_relatives.py` |
| Integrity | Nobody is their own parent or spouse, nobody is the same child's parent twice, no loops of ancestry, no parent born after a child (checked again when a birth date changes), no death before birth, no marriage that ends before it starts, at most two birth parents — explained in plain words when refused | `backend/tests/domain/test_kinship_rules.py`, `backend/tests/api/test_kinship.py` |
| Time tower | The default view: the whole family in 3D, one ball per person, higher for later births (or one ring per generation when fewer than half of the people have a birth year), each family line in its own colour and sector; tap a ball, search or pick a relative to fly to them, ask how two people are related, overview, side and top views; on a phone the person opens in a bottom sheet with the controls under the thumb | `frontend/src/features/tower`, `frontend/e2e/time-tower.spec.ts`, `backend/tests/api/test_family_tree_graph.py` |
| Cards | An hourglass of ancestors above and descendants below, couples side by side, children under the couple, repeated ancestors marked; pan and zoom with mouse, trackpad or touch | `frontend/src/features/chart`, `backend/tests/api/test_chart.py` |
| Photos | Upload a portrait (resized in the browser), shown on the profile and on chart cards; type checked by content, not by name | `backend/tests/api/test_photos.py` |
| GEDCOM | Import GEDCOM 5.5.1, 7.0 and GEDZIP with a preview of what will be added and what is skipped and why, all or nothing; export all three | `backend/tests/adapters/gedcom`, `backend/tests/api/test_gedcom.py` |
| Scale | A 5,000-person file imports in under 30 seconds (an administrator's tree); the API answers that tree's chart and the whole tree in under a second each; the chart takes the same number of SQL queries for a small family and a large one (four for the family graph itself) | `backend/tests/api/test_performance.py` (the one-second tests run without coverage), `test_chart.py` |
| Member trees | Each member's tree holds up to 2,000 people, 10,000 parent links and marriages and 200 MB of family data and photos, and imports files up to 20 MB; an administrator's tree is held only to 50,000 people and the same 20 MB uploads; a change past a limit is refused with a plain explanation | `backend/tests/api/test_allowances.py`, `backend/tests/domain/test_allowances.py` |
| Demo sandbox | Each guest gets a private copy of the demo family that holds up to 300 people, 1,500 parent links and marriages and 2.5 MB of family data and photos, and imports files up to 2 MB; a test fills a sandbox to every limit with worst-case data and proves that 500 of them stay under 2 GiB on disk; a change past a limit is refused with a plain explanation, and changes to one tree take turns | `backend/tests/api/test_allowances.py`, `test_family_tree_locking.py`, `backend/tests/adapters/test_family_tree_room.py` |
| Languages | The interface in English, Russian and Serbian (Cyrillic): three flags in the header switch the language at once and the browser remembers the choice; a link with `?lang=ru` or `?lang=sr` opens the app in that language; dates, counts and the server's error messages follow the language (field-level details from the server stay in English), while names, places and biographies stay as written | `frontend/src/i18n`, `frontend/e2e/languages.spec.ts`, `languages-phone.spec.ts` |
| API | Every endpoint documented as OpenAPI 3 at `/api/docs/` | `backend/tests/api/test_schema.py` |

## Quick start

With Docker:

```bash
cp .env.example .env
docker compose up --build
```

Open http://localhost:8080. A stand-in gateway signs you in as a local guest, who gets a private copy of the demo family.

Without Docker you need Python 3.13, Node 24 (see `.nvmrc`) and a PostgreSQL 16+ database:

```bash
cd backend
python3.13 -m venv .venv
.venv/bin/pip install --require-hashes -r requirements-dev.txt
cp .env.example .env            # then point POSTGRES_* at your database
set -a; . ./.env; set +a
.venv/bin/python manage.py migrate
.venv/bin/python manage.py issue_development_identity .dev-identity
.venv/bin/python manage.py runserver 8000

cd ../frontend                   # in a second terminal
nvm use
npm ci
npm run dev                      # http://localhost:3000
```

The Vite dev server forwards `/api` to Django and adds the development token, exactly as the production gateway adds the real one.

On an Intel Mac, PyPI has no prebuilt wheel of the locked `cryptography` (its macOS wheels are for Apple silicon only), so `pip` compiles it from source, which needs a Rust toolchain.

## Architecture

```mermaid
flowchart LR
    browser["Browser<br/>React SPA"] -->|HTTPS| caddy["Caddy"]
    caddy --> proxy["oauth2-proxy"]
    proxy -. "sign-in" .-> keycloak["Keycloak"]
    proxy -->|"X-Forwarded-Access-Token"| web
    subgraph web["web container (gunicorn: the API and the built SPA)"]
        api["api<br/>DRF views · DTOs · auth"] --> domain["domain<br/>entities · rules · services · ports"]
        api --> root["dependencies.py<br/>composition root"]
        root --> domain
        root --> adapters["adapters<br/>ORM repositories · GEDCOM · JWT · demo"]
        adapters -. "implement the ports" .-> domain
    end
    adapters --> db[("PostgreSQL")]
    adapters -->|"signing keys (JWKS)"| keycloak
```

Inside the web container the arrows are imports: `api` asks the composition root for its services, the root builds the adapters and the domain services, and the adapters implement the domain's ports. The domain imports nothing but itself and the Python standard library.

- **Hexagonal backend.** `backend/family_tree/domain` holds frozen dataclasses, the kinship rules and the services, and knows nothing about Django. Ports are `typing.Protocol`s; `adapters/persistence` implements them with the ORM (every table has an entity, a mapper and a model), a Unit of Work owns transactions, and the database clock writes the timestamps. `api` only translates HTTP into domain calls; `dependencies.py` is the one place that wires them together.
- **One authentication path.** The app trusts no identity header on its own: every API call that reads or changes a family tree needs a Keycloak access token, which the app verifies itself (signature from the realm's key set, issuer, audience `familytree`, expiry; RS256, PS256 or ES256 only). At the app level the health check `/healthz` and the OpenAPI pages `/api/schema/` and `/api/docs/` answer without a token; on the live instance the gateway in front lets none of them through without a sign-in. Members get a private tree; a guest gets a sandbox per sign-in session, seeded with the demo family and wiped nightly by `demo-reset`. Locally the same code verifies a development token signed by a key made on your machine — there is no switch that turns authentication off.
- **A fixed number of queries.** For the cards view a recursive CTE walks ancestors and descendants in one query; marriages, people and parent links follow in three more, however large the family. For the time tower the whole tree is read in three queries (`/api/trees/<tree_id>/graph/`). Both layouts run in the browser: the tidy hourglass with pedigree collapse in `frontend/src/features/chart/layout`, the tower's generations, rings and family lines in `frontend/src/features/tower/layout`, drawn with three.js in `frontend/src/features/tower/scene`.
- **Dates as genealogists write them.** A `GenealogicalDate` is a qualifier plus a calendar date with optional month and day; rules compare the earliest and latest possible days, so "about 1815" never contradicts "1809". "Before 1790" and "after 1790" include 1790 itself, as GEDCOM 7.0 defines `BEF` and `AFT`.
- **Append-only migrations.** The 2023 migration `0001_initial` is kept as it shipped; later migrations move its table into the new model and carry any old rows across.
- **Frontend.** React 19, React Router, TanStack Query, TypeScript strict, SCSS modules on design tokens with light and dark themes, three.js for the tower and d3-zoom for the cards. Server state lives in TanStack Query hooks, called by the `*Page` presenters and by the components that act on their own (the kinship dialogs and panels, the photo panel, the profile header and the app layout); no `*View` component calls a query or a mutation. Interface text lives in one catalogue per language (`frontend/src/i18n`).

## Development

| Task | Backend (`backend/`) | Frontend (`frontend/`) |
|---|---|---|
| Lint | `ruff check . && ruff format --check .` | `npm run lint` |
| Types | `mypy .` (strict) | `npm run typecheck` |
| Tests | `python -m pytest --cov` (≥ 90 % lines and branches) | `npm run test:coverage` (≥ 80 %) |
| Advisories | `pip-audit --require-hashes -r requirements.txt -r requirements-dev.txt` | `npm audit --omit=dev --audit-level=low` (shipped packages), `npm audit --audit-level=low` (all) |
| End to end | — | `npx playwright test` against `docker compose up` |

The timing tests skip themselves under coverage; run them with `python -m pytest tests/api/test_performance.py tests/adapters/gedcom/test_performance.py`.

Apart from the 2023 header of migration `0001_initial`, which ships unchanged, the code has no comments or docstrings and no function longer than 30 lines (TypeScript does not count blank lines): `backend/tests/test_code_rules.py` and the ESLint rules `code/no-comments` and `max-lines-per-function` enforce it, and `code/no-literal-text` keeps interface text out of the components and in the language catalogues.

CI (`.github/workflows/ci.yml`) runs on every push to `dev` and on pull requests into `dev` and `main`: the lint, type, test and end-to-end rows above, the backend advisories, the shipped-package audit of the frontend, Django's deployment checks, a check that the migrations match the models, a production build of the SPA and a build of the image. On pushes it also publishes the image, starts the production compose file with throwaway secrets and runs `deploy/smoke.sh`. Both full audits run every week (`.github/workflows/audit.yml`). A green `dev` commit is promoted to `main`, which deploys it (`deploy.yml`).

## Operating the live instance

Family Tree remembers the day each member was last active (written at most once a day). Long-inactive members are cleaned up by hand, never on a timer, with two commands inside the running `web` container:

```bash
docker compose exec -T web python /app/manage.py inactive_members 365                              # how many members, and who has been inactive for 365+ days
docker compose exec -T web python /app/manage.py remove_inactive_members_and_abandoned_trees 365   # clean up after exactly those members
```

The list shows only each member's Keycloak subject and last-active date (UTC). The cleanup deletes the family trees whose every member is on that list, with everything in them. In the other trees those members leave, and the people they invited pass up to the nearest member who stays; a member who started such a tree stays its creator. A member left without a tree is removed. Guests, administrators (realm role `ADMIN`) and members not seen since activity tracking began are never listed or removed. The Keycloak account stays in place, so a returning member starts without a tree.

A member who asks for their account to be deleted is removed with one more command:

```bash
docker compose exec -T web python /app/manage.py remove_member_account <subject> --hand-over <tree id>=<member id>
```

The trees where they are alone are deleted with everything in them; their other memberships end, the people they invited pass up, and their invitation links stop working. Each shared tree they started needs a `--hand-over` to another of its members: without exactly one for each, the command lists those trees with their members and changes nothing. The people they added stay in the shared trees. Deleting the Keycloak account is a separate step.

## API

The OpenAPI schema is served at `/api/schema/` and rendered at `/api/docs/`. All paths live under `/api/` and end with a slash; errors are always `{"error": {"code", "message", "fields"}}`.

## Roadmap

Not built yet, in rough order: sources and citations, more events (baptism, burial, residence, occupation) instead of skipping them on import, places as their own records with maps, several trees per person and sharing a tree with relatives, privacy rules for living people, a timeline view, and undo.

## License

MIT — see [LICENSE](LICENSE). Made by [Albert Luppol](https://albert.luppol.com).
