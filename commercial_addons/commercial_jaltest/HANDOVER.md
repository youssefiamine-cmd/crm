# HANDOVER — commercial_jaltest

Working rules and the Odoo 19 API reference live in `CLAUDE.md`. This file describes the
module as it stands and records what was learned building it.

## What it is

A standalone Odoo 19 application serving **one workflow**:

> import prospects from Excel → qualify them → convert the interested ones to contacts
> in one click → work each contact through a six-tab form → close.

No accounting, no sale orders, no products, no dashboard, no reports. `static/` holds
**exactly one** stylesheet, `static/src/scss/jaltest_form_layout.scss` — the deal form's
layout depends on it, so it must not be removed; keep the count at one. Depends on
`base`, `mail`, `calendar`, `contacts` and nothing else. Unrelated to the
`jaltest_service` module in `C:\OdooProjects\custom_addons`.

The rework was built on `import-flow` and merged into **`main`** (the branch was called
`master` until the merge, and renamed for clarity). The pre-rework version — dashboard,
reports, sale/account integration — remains in history up to commit `97aed9b`, and the
`import-flow` branch is kept as the record of the seven phases.

## Where it lives, and how it moves between the two machines

`origin` is **`https://github.com/abouelaecha/commercial-jaltest`**, and it is
**private**. It was created public by mistake and switched to private in the browser
before anything was pushed; the commits were then force-pushed, overwriting GitHub's own
initial commit.

**The repository must stay private.** 18 commits carry the development Postgres password
in their tree (`23f65bc`..`569cfb6`); `e7ccd75` scrubbed the files but not the history.
Making the repository public would republish all of it. See *Credentials* in `CLAUDE.md`
for why the password was not rotated.

This project moves between two PCs, and the transfer is now **`git push` / `git pull`**
against that remote — not a copied folder. Because the history has been force-pushed
once, a pull on the far side can need more than a fast-forward; check before assuming.

**What does not travel: `.claude/`.** It is git-ignored by the repository, so a clone or
a pull brings the code, `CLAUDE.md` and `HANDOVER.md` — and **no session history, no
transcript, no `settings.local.json`**. A session on the other machine starts with zero
context. **These two documents are the entire handover.** Anything the next session will
need must be written into one of them, or it does not survive the switch. The exclusion
is deliberate: `settings.local.json` quotes approved commands verbatim, password
included.

## The day-to-day path

1. **Import** — *Prospects → Importer Excel*. Upload an `.xlsx`, read the summary and
   the first five mapped rows, then confirm. Nothing is written before that.
2. **Qualify** — fix statuses inline in the Prospects list; several rows at once with
   the checkboxes.
3. **Convert** — tick the interested rows → *Action → Passer en contact*. One deal per
   partner, and you land on the resulting contacts list.
4. **Work** — open a contact and go through the six tabs, uploading the three PDFs.
5. **Close** — *Clôturer le dossier*, which requires the invoice PDF.

## Menus

```
Commercial Jaltest
├── Prospects               (res.partner, commercial_stage = prospect)
├── Contacts                (commercial.deal, list first)
├── Produits                (jaltest.product, kanban first — sequence 22)
├── Pipeline                (commercial.deal, kanban by state, En cours filter on)
└── Agenda                  (calendar of commercial.demo — one click, no submenu)
```

## Models

**`res.partner`** — `commercial_stage` (prospect / contact / client / lost, *no
default*), `commercial_user_id`, `prospect_date`, `social_source`,
`jaltest_interest_ids` (Many2many → `jaltest.interest`), `prospect_status` (default
`pending`), `import_batch`, `jaltest_needs` (Text), `demo_requested` (a single
checkbox — ticking it schedules the demonstration and its calendar event),
`equipment_ids` / `equipment_count`, and the secondary-contact block.

**`jaltest.interest`** — the gamme catalogue: `name`, `code` (unique, what the import
matches), `sequence`, `color`, `active`. Seeded with CV / AGV / OHW / MHE / MARINE /
UNIVERSITY; the import creates any gamme the file names and the catalogue lacks, after
announcing it in the preview.

**`jaltest.product`** (`19.0.10.0.0`) — the product catalogue: `name`, `default_code`
(unique), `description`, `sequence`, `active`. **No price field**, so there is none to
hide. Its own kanban / list / form / search views — never an inherited extension of the
Sales product views, so nothing here can affect Sales. Seeded with four JAL- articles
from `data/jaltest_product_data.xml` under `noupdate="1"`, so on-screen edits survive
`-u`. Retired by archiving, never deletion — an `unlink` would strip the product from
equipment lines that reference it. **Deliberately not `product.template`**: that would
have required `product` in `depends`, which this module forbids, and would have shared
records with the Sales app.

**`jaltest.equipment`** (`19.0.4.0.0`) — one unit of hardware held by a customer:
`partner_id` (cascade), `product_id` (→ `jaltest.product`, `set null`), `product_ref`,
`product_name`, `expiry_date`, `serial_number`. `res.partner` carries a stored
`equipment_count` for the list column; expiry is searched through three filters rather
than stored, since a stored "expired" would be wrong the next morning.

**`product_ref` is a plain editable Char, filled by an `@api.onchange` only when
empty** — never a `related`, not even stored with `readonly=False`. A related field is
a computed field whose dependency is `product_id`, so the ORM would recompute it on
every product change and overwrite a hand-typed reference. Licences and cables take the
catalogue reference; the Jaltest hardware interface has a different one per physical
unit, typed by the salesperson. `expiry_date` and `serial_number` belong to the unit
and the onchange never touches them.

**One list view, three screens.** The deal form and the partner form used to declare
their own inline `<list>`, which replaces the comodel's view entirely — the same
columns written three times, and a new column reaching only one screen. Both are gone;
all three render `view_jaltest_equipment_list`. Each field keeps its own `context`,
which is per-screen and cannot live in the shared view.

**`commercial.demo`** — scheduling with two-way `duration` ↔ `date_stop`, calendar
sync, `auto_created` flag.

**`commercial.deal`** — the six-tab form. `state`: `prospect → contact → demo →
quotation → signed → invoiced → done`, plus `cancel` (the `signed` stage is labelled
**Bon de commande** since `19.0.5.0.0`; the key is unchanged). The three document PDFs,
dates, `signed_by`, `invoice_number` (plain Char), closing note, and `state_since` /
`days_in_state` for the Pipeline card.

Since `19.0.6.0.0` it also carries the **inline demonstration**, eight fields, **none
stored**: `current_demo_id` (the open demonstration — earliest upcoming, else most
recent past; `cancel` and `done` never qualify), the five editable
`demo_date_start` / `demo_duration` / `demo_location` / `demo_contact_id` /
`demo_notes` sharing one inverse, and `previous_demo_ids` / `previous_demo_count`.
Ticking *Démonstration demandée* on the deal creates nothing until the record is
saved; un-ticking deletes, and refuses when a report or result would be lost — the
error points at the Agenda. The partner form keeps its old behaviour — see CLAUDE.md
for why the two diverge.

**`demo_requested` is the deal's own stored Boolean since `19.0.8.0.0`** — it used to
be `related` to the partner, so two deals on one client shared a single answer and the
list column could read *Oui* with no demonstration on that deal. The partner keeps its
own flag, untouched; the two no longer talk. The column now follows the deal's switch,
and does **not** change when a demonstration is marked done or cancelled.

**The stage follows the switch, one way only.** Creating the demonstration on save
moves the deal from `contact` to `demo`, stamping `state_since` through the normal
write path. Only from `contact` — a deal at quotation or later stays put — and nothing
here ever moves a deal backwards: un-ticking deletes the demonstration and leaves the
stage alone. The *Passer au devis (sans démonstration)* button on the Démonstration
tab moves `contact` → `quotation`, and appears only when the switch is off and the
deal is at contact.

**`19.0.7.0.0` added the account-request document** to the Information client tab:
`account_request_file` (`Binary`, `attachment=True`, so the bytes go to
`ir.attachment` and only the filename takes a column) and `account_request_filename`,
in a group between *Besoins Jaltest* and *Équipement*.

**The Démonstration tab plans; the Agenda does the rest.** On screen: the switch,
*Personne rencontrée*, *Date et heure de début*, *Durée (heures)*, then the
collapsed *Démonstrations précédentes*, read-only and hidden when empty. Completing
a demonstration, writing its report and deleting it are all done from its own form
under the Agenda menu. `demo_location` and `demo_notes` remain on the model but are
not displayed here, so a demonstration created from this tab always takes the
client's address and an empty report.

**`commercial.prospect.import`** — the transient import wizard.

## Design invariants — do not break these

- **`_advance_to()` never moves state backwards.** That is what makes every workflow
  button idempotent; a double click is a no-op, not a rewrite.
- **Document rules are enforced twice, on purpose.** The buttons raise `UserError` for a
  good message; `_check_required_documents` (`@api.constrains`) re-checks on every write
  so RPC, imports and server actions cannot skip a documentary step. No `signed` without
  the signed quotation PDF; no `done` without the invoice PDF.
- **Deleting a calendar event must never delete a demonstration.** `calendar_event_id`
  is `ondelete='set null'` and is always read through `_get_live_calendar_event()`.
- **`commercial_stage` has no default.** With one, every supplier, employee contact and
  the company itself would land in the Prospects menu.
- **Converting never demotes a client.** `client` means "has bought"; the deal's state
  says where the current sale stands. A renewal creates a new deal and leaves the stage
  alone.
- **Conversion skips only on an OPEN deal** (`state not in ('done', 'cancel')`). A
  closed or cancelled deal does not block a new one.
- **Un-ticking `demo_requested` never deletes real work — on the partner form**, where
  it removes only an `auto_created`, `draft`, result-less, report-less demonstration. On
  the **deal** form the rule is deliberately the opposite: it deletes the current
  demonstration, and raises a `UserError` when that would lose a result or a report.
- **`Annuler` may not be deleted from the deal form, and must stay outside
  `deal_closing`.** It is the only way to cancel a deal from the interface, and the
  section it used to live in now shows only at `done` — while the button hides at
  `done` and `cancel`, so inside it would be visible exactly never. The kanban is no
  substitute: `state` gained `group_expand` in `19.0.10.0.0`, but `prospect` and
  `cancel` are deliberately absent from the fixed list, so there is still no empty
  *Annulé* column to drag into, and `statusbar_visible` omits `cancel`.
- **Nothing is written by the import before confirmation**, and the write is a single
  `create()` — one transaction.
- **The six sections, their order and their visibility are asserted by a test.** They
  were notebook tabs until `19.0.9.0.0`; the form has no `<notebook>` now, and each
  section is a named `<div>` shown only at its own stage:

  | # | `name=` | shown when |
  |---|---|---|
  | 1 | `deal_jaltest` | `contact`, and also `prospect` / `cancel` |
  | 2 | `deal_demo` | `demo` |
  | 3 | `deal_quotation` | `quotation` |
  | 4 | `deal_signed_quotation` | `signed` (labelled *Bon de commande*) |
  | 5 | `deal_invoice` | `invoiced` |
  | 6 | `deal_closing` | `done` |

  Section 1 covers `prospect` and `cancel` on purpose: without that, *Remettre en
  brouillon* — which writes `prospect` — and every cancelled deal would show an empty
  form under the header. `name=` is the stable column; line numbers are no longer
  tracked.

  Asserted twice, and only one of the two runs here: `test_tab_order_and_content`
  (`tests/test_deal_form.py:56-61`) compares the `string=` list read from the arch and
  is green; the browser test (`tests/test_deal_form.py:173-175`) compares the rendered
  `.o_notebook .nav-link` labels and is skipped. The three documentary tabs
  (`deal_quotation`, `deal_signed_quotation`, `deal_invoice`) are additionally asserted
  to be upload-only — `widget="pdf_viewer"` with a `filename`, and **no button**.

## Conventions

- All user-facing strings are French, wrapped in `_()`. No `i18n/` directory, no `.pot`.
- Comments are French and explain *why*, usually recording a trap, often with an
  `odoo/…py:line` reference.
- Header on every Python file: `# Part of the Commercial Jaltest project.`
- Section separators: `# ---…---` in Python, `<!-- ===…=== -->` in XML.
- **Bump the manifest version on any phase that changes fields** — a migration directory
  only runs when `installed_version < dir_version <= manifest_version`.

## Traps hit while building this — each one cost real time

**Assets.** `ir_asset._get_paths` (`ir_asset.py:366-367`): a non-wildcard path matching
no file on disk is taken for an attachment URL and added to the bundle with
`full_path=None`. No exception, no warning, no traceback — SCSS compilation then fails
and the web client renders **blank on HTTP 200**. One bad path poisons the whole bundle,
so this is never a local failure.

The rule that keeps it safe: **create the file on disk, verify it is there, and only
then add the manifest entry** — never the reverse. After any asset change, measure the
bundle rather than assuming: `bundle.files` must contain no entry whose `filename` is
falsy, and `bundle.css_errors` must be empty. And **never use a core SCSS variable in
module SCSS** without checking it is in the bundle's scope — an undefined variable fails
compilation, which is the blank-client failure again; write plain values with a comment
pointing at the core variable.

There is exactly one asset file today, `static/src/scss/jaltest_form_layout.scss`. The
trap is about declaring paths that resolve to nothing, **not** about having a `static/`
directory — see *The deal form layout* in `CLAUDE.md` for what that stylesheet does and
why it is load-bearing.

**`implied_ids` with `(4, ...)`.** Link-4 only ever *adds*. Removing a group from the
XML leaves it attached on an already-installed database — a fresh install looks correct
while the upgraded one silently keeps the old rights. Use `(6, 0, [...])`.

**Removed fields really drop their column.** Verified against `information_schema`.
Anything worth keeping must be migrated in a `pre-` script *before* the registry update.
Both migrations here do that.

**Translated fields are jsonb holding only installed languages.** `res_country.name` is
`{'en_US': 'Belgium'}` on an English-only database, so "Belgique" matches nothing —
while France and Portugal work, because they are spelled the same in both languages,
which disguises the bug. `_build_country_index` reads every translation in the jsonb
*plus* a `COUNTRY_FR` table. **Installing the French language pack fixes the cause**:
`base/i18n/fr.po` ships `model:res.country,name:base.*` entries, and installing a
language writes them into the jsonb.

**`BadgeField` has no edit mode.** A `widget="badge"` column in an `editable` list
cannot be corrected inline. The Prospects list uses `decoration-*` instead — coloured
and still editable; the badge is kept on the form.

**List header buttons need `display="always"`.** The default is `"selection"`
(`views/utils.js:236`), which hides the button until rows are ticked.

**`ir.actions.server` restricts by `group_ids`** (`ir_actions.py:661`), not the pre-19
`groups_id`.

**XML comments cannot contain `--`.** `<!-- ---- Étape 1 ---- -->` is not well-formed.

**`ir.binary._get_stream_from()` needs an HTTP request** — it reaches `request.db` and
raises `RuntimeError: object is not bound`. Read the `ir.attachment` directly in tests.

**Two fields on one model may not share a `string=`** — Odoo warns at load.

## Running and testing

Launch (the module path is passed on the command line; neither `odoo.conf` nor
`jaltest_install.conf` lists `commercial_addons`, and the latter still points at the
stale 20260702 build):

```
"C:\Program Files\Odoo 19.0.20260711\python\python.exe" ^
  "C:\Program Files\Odoo 19.0.20260711\server\odoo-bin" ^
  -d commercial_jaltest_db ^
  --addons-path "C:\Program Files\Odoo 19.0.20260711\server\odoo\addons,C:\OdooProjects\commercial_addons" ^
  --db_host localhost --db_port 5432 --db_user odoo --db_password YOUR_DB_PASSWORD ^
  --http-port 8069
```

Tests — **run from PowerShell, not Git Bash**:

```
… -u commercial_jaltest --test-enable --test-tags "/commercial_jaltest" ^
  --stop-after-init --http-port 8099
```

Bash rewrites the leading slash of `/commercial_jaltest` into a Windows path; Odoo logs
`Invalid tag C:/Program Files/Git/commercial_jaltest`, runs **0 tests**, and still
reports `0 failed, 0 error(s)`. A green run that tested nothing.

Piping a script into `odoo-bin shell` has two Windows hazards: PowerShell's `|` prepends
a UTF-8 BOM (`SyntaxError: invalid non-printable character U+FEFF`) — use Bash `<`
redirection; and stdin is decoded with the console codepage, so **write verification
scripts in `\uXXXX` escapes or keep them ASCII**, or accented literals arrive corrupted.

**120 tests, 119 green, 1 skipped**, measured on 6 August 2026 on
**`commercial_jaltest_test`** — a throwaway database built with `-i`, not the working
one. The skipped one is `test_pdf_viewer_renders_in_browser` — see *Not done*.

**Run the suite against a throwaway database, not `commercial_jaltest_db`.** The
working database has Sales and other apps installed, and that is precisely how a test
depended on `supplier_rank` — a `product` field, absent from this module's `depends` —
and passed for weeks. `-u` on the working database can never catch that class of
accidental dependency; `-i` on an empty one catches it immediately.

The count has grown with each feature: 21 at the time of the first handover, 61 after
the rework, 73 with the Pipeline kanban, 99 with the inline demonstration, 109 once the
deal took over its own switch, 120 with the product catalogue
(`tests/test_product_catalogue.py`, 11 tests). Recount from the run, not from this
line — it is the figure that goes stale first.

**The kanban `group_expand` has no test**, and a naive one would pass while proving
nothing: on the web path the expansion only happens when the context carries
`read_group_expand`, which the web client sets and a direct `web_read_group` call does
not. Without it the call returns the populated groups only, and the test would "pass"
against exactly the behaviour it means to rule out.

## The development database is empty, on purpose

**On 5 August 2026 the business data in `commercial_jaltest_db` was deleted
deliberately, by the user, from the browser.** It is not lost and not corrupt: the
~547 imported prospects, the 12 deals and the demonstrations were cleared to start
clean.

| | before | after |
|---|---|---|
| `commercial.deal` | 13 | **0** |
| `commercial.demo` | 8 | **0** |
| visible `res.partner` | ~550 | **3** |

Three partners survive **archived rather than deleted**, because another module holds
them: *Garage Bennani SARL* (posted invoice `INV/2026/00001`), *Agri Services Dubois*
and *ahmed garage* (`sale.order` records). `account/models/partner.py:792-804` refuses
to delete a partner carrying an `account.move` in `draft` or `posted`, and
`sale_order.partner_id` is `ondelete=restrict`. Archiving was the clean way out;
neither accounting nor sales data was touched.

**So the screens are empty and that is expected.** Import a prospects file to have
something to click. The test suite builds its own data and depends on none of this.

## Verified end to end on a clean database

**What this run covers, and when.** It is a *functional and data* pass — import,
conversion, demo scheduling, the documentary rules and renewal. It was measured
**before** the deal form layout work (`c4d3876`, `569cfb6`, `573f77a`), so it says
nothing about the centred sheet, the single scrollbar, the chatter band or the field
borders, and it has never covered the PDF viewer rendering on screen. Those are
either verified by hand or not verified at all — the table below is not evidence for
them. It has not been re-run since.

Fresh install (~82 s), then a 30-row Moroccan list with deliberate bad rows:

| step | result |
|---|---|
| rows read | 30 |
| valid / duplicates / rejected | 27 / 2 / 1 |
| countries unmatched | 1 (`Wakanda`) |
| ignored columns | `Remarque interne` |
| partners written at preview | **0** |
| imported | 27 — statuses 19 interested / 4 not / 4 pending |
| countries | MA 22, DZ 1, TN 1, FR 1, ES 1, empty 1 |
| after qualifying one row | 20 interested |
| converted | 20 deals, 7 skipped and named |
| second conversion | 0 new, 0.00 s |
| validated demo | demo + calendar event, next working day 10:00 |
| six tabs | both hard rules refused correctly; 3 PDFs stored as `application/pdf` |
| renewal after closure | 2nd deal created, partner stays `client` |

Import 0.10 s to analyse, 0.24 s to write. Conversion 0.16 s for 20.

## Moving this to a production database

The Windows service `odoo-server-19.0` is managed by NSSM and runs:

```
python.exe "…\server\odoo-bin" -c "C:\Program Files\Odoo 19.0.20260711\server\odoo.conf"
```

It passes **no `--addons-path`**, so the only way it can find this module is through
`odoo.conf`. That file currently lists `custom_addons` but **not** `commercial_addons`.

### 1. Add the addons path permanently

Edit `C:\Program Files\Odoo 19.0.20260711\server\odoo.conf` **as Administrator** (it is
under `Program Files`) and append the directory to `addons_path`:

```ini
addons_path = c:\program files\odoo 19.0.20260711\server\odoo\addons,C:\OdooProjects\custom_addons,C:\OdooProjects\commercial_addons
```

One line, comma-separated, no quotes, no trailing comma. The service runs as
`LocalSystem`, which can read `C:\OdooProjects\` — if the module is ever moved to a user
profile or a network share, grant that account read access or the module silently will
not be found.

### 2. Create the production database and install without demo data

With the service **stopped**, so it does not hold the port or the registry:

```
net stop odoo-server-19.0

"C:\Program Files\Odoo 19.0.20260711\python\python.exe" ^
  "C:\Program Files\Odoo 19.0.20260711\server\odoo-bin" ^
  -c "C:\Program Files\Odoo 19.0.20260711\server\odoo.conf" ^
  -d jaltest_prod ^
  -i commercial_jaltest ^
  --without-demo=all ^
  --stop-after-init --no-http
```

`--without-demo=all` is the switch that matters: it keeps the four demo partners and
demonstrations out of the live database. (`odoo.conf` already sets `with_demo = False`,
but pass the flag explicitly — it is the one that is unambiguous at install time.)

Expect roughly 80–120 seconds. A clean run logs
`Module commercial_jaltest loaded` with no `ERROR` or `Traceback`.

### 3. Point the service at that database and restart

In `odoo.conf`:

```ini
db_name = jaltest_prod
dbfilter = ^jaltest_prod$
list_db = False
```

`dbfilter` and `list_db = False` stop the database manager and the database picker being
reachable from the browser — worth doing before the server is exposed to anyone.

```
net start odoo-server-19.0
```

Then browse to `http://<host>:8069`, log in, and confirm the **Commercial Jaltest** menu
shows exactly Agenda / Prospects / Contacts.

### 4. Assign the groups

Nobody sees the module until they are in a group. Under *Settings → Users*, give each
salesperson **Commercial Jaltest : Commercial / Utilisateur** and the manager
**Commercial Jaltest : Commercial / Responsable**. The user group sees only its own
prospects, demonstrations and deals; the manager sees everything.

**That group is now sufficient on its own — it was not before.** `base.group_user` grants
only *read* on `res.partner` (`r=1 w=0 c=0 u=0`), so a salesperson holding just the
Jaltest group could not import, could not qualify a status inline and could not convert:
every one of those writes or creates a partner, and all three failed with `AccessError`.
The module now ships its own `res.partner` access row plus two record rules — one
confining a salesperson's writes to the commercial pipeline, one permissive counterweight
without which installing this module would take away the administrator's right to edit a
supplier from Contacts. **Do not hand out `base.group_partner_manager` to work around a
rights problem**; see *`res.partner` rights* in `CLAUDE.md` before changing anything under
`security/`.

### 5. Recommended before the first real import

Install the **French language pack** (*Settings → Translations → Languages*). It writes
French country names into `res_country.name`, which is what makes `Maroc`, `Algérie`,
`Tunisie` and the rest match from the jsonb rather than from the module's fallback
table. See the country trap above.

### Upgrading later

```
net stop odoo-server-19.0
… odoo-bin -c "…\odoo.conf" -d jaltest_prod -u commercial_jaltest --stop-after-init --no-http
net start odoo-server-19.0
```

Take a `pg_dump` first. Two migration scripts live under `migrations/`; they only run
when the manifest version is higher than the installed one, so **keep bumping it** on any
change that adds or removes a field.

## Not done

- **The PDF viewer has not been confirmed on screen by an automated test.** The widget
  is registered, renders an iframe onto `/web/content`, PDF.js exists on disk and the
  stored bytes begin `%PDF-` — but the browser test in `tests/test_deal_form.py` is
  **skipped**, because Odoo drives Chrome over the DevTools websocket and
  `websocket-client` is not installed. Chrome itself is present.
  **Status: verified by hand in the browser, not by test.**
- No `i18n/` catalogue; French strings are literals in source.
- Bulk conversion is synchronous and linear (~7 ms and ~4 SQL queries per row, measured
  50→800). 200 rows block the UI ~1.4 s, which is fine; ~800 take ~6 s and start to read
  as a hang. The residual cost is inherent per-record work — one
  `ir.sequence.next_by_code` per deal plus `mail.thread` tracking — so it will not
  micro-optimise away. **If thousands are ever converted at once**, move the work off
  the request (a `queue_job` worker, or an `ir.cron` draining a pending flag) rather
  than tuning the loop. Not needed at today's volumes.
