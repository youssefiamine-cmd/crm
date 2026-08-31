# CLAUDE.md — commercial_jaltest

Instructions for any Claude session working on this module. Read this before touching
code. `HANDOVER.md` covers what the module *is*, how it was measured, and how to deploy
it; this file covers how to work on it without repeating mistakes already made.

## What this module is

`commercial_jaltest` — a standalone Odoo 19 application serving **one workflow**:

> import prospects from Excel → qualify them → convert the interested ones to contacts
> in one click → work each contact through a six-tab form → close.

Anything that does not serve that workflow does not belong here. There is **no
accounting, no sale orders, no products, no dashboard and no reports** — all of it was
deliberately removed. Do not reintroduce any of it. `static/` holds exactly one
stylesheet, `jaltest_form_layout.scss`; keep it that way.

Five menus — three until `19.0.5.0.0` added *Pipeline*, five since `19.0.10.0.0`
added *Produits*:

```
Commercial Jaltest
├── Prospects          (10)
├── Contacts           (20)   ← la liste, route quotidienne vers le formulaire
├── Produits           (22)   ← le catalogue jaltest.product, kanban par défaut
├── Pipeline           (25)   ← le kanban par étape, ajouté en 19.0.5.0.0
└── Agenda             (30)   ← le calendrier, un seul clic depuis 19.0.5.0.0
```

*Pipeline* and *Contacts* are **the same records, the same search view and the same
kanban arch**; only the view order differs (`kanban,list,form` against
`list,kanban,form`). Adding a second kanban view so the two could show
different cards was considered and rejected — two arches differing only in card
contents drift.

The deal pipeline is `prospect → contact → demo → quotation → signed → invoiced → done`,
plus `cancel` off-sequence. "Devis" and "Facture" are **PDFs produced outside Odoo and
uploaded**; nothing is generated. `invoice_number` is a plain `Char` typed by hand.

**It is autonomous.** `depends` is `base`, `mail`, `calendar`, `contacts` — nothing else,
ever. It has no relationship to the `jaltest_service` module in
`C:\OdooProjects\custom_addons`, despite the similar name. Do not import from it, do not
reference it, do not add it to `depends`.

## Working rules — these override default behaviour

1. **Wait for the user's OK between phases.** Finish, report, stop. Do not start the
   next phase unprompted.
2. **Before deleting anything, say in plain words what will be lost.** No silent
   overwrites of files, records or database state. Describe the loss, then wait.
3. **Never add a localization module to `depends`.** Not `l10n_fr`, not `l10n_*`, not
   any country pack, under any circumstances.
4. **Never guess the Odoo 19 API.** Read the local source. See the table below.
5. **Never install a Python package without asking first.**
6. **Measure, don't assume.** "Present in the bundle" is not "renders on screen"; a
   *skipped* test is not a *passing* test. Report what was actually observed.

## Environment

**Two machines, two different Odoo builds.** This is not cosmetic: it decides which
source tree "read the local source" resolves to, and every path below changes with it.

| PC | Odoo build | installed at |
|---|---|---|
| **office** (this one) | **19.0.20260702** | `C:\Program Files\Odoo 19.0.20260702\server` |
| **home** | **19.0.20260711** | `C:\Program Files\Odoo 19.0.20260711\server` |

Check which you are on before copying any command:
`Get-ChildItem 'C:\Program Files\' -Filter 'Odoo*' -Directory`.

- Source to read when unsure: `…\<build>\server\odoo\addons`
- ORM core: `…\server\odoo\orm\models.py` (Odoo 19 moved it out of `odoo/models.py`)
- Development database: `commercial_jaltest_db` (exists on both)
- Windows service `odoo-server-19.0` (NSSM) runs `odoo-bin -c "…\server\odoo.conf"`

**`odoo.conf` does not list this module's directory.** On the office PC its
`addons_path` is `…\odoo\addons,C:\OdooProjects\custom_addons` — `commercial_addons` is
absent, so **`--addons-path` must be overridden on the command line every time**. The
service passes no `--addons-path` at all, which is why the production step in
`HANDOVER.md` edits `odoo.conf` instead.

### Office PC — launch (verified working, `20260702`)

```
& 'C:\Program Files\Odoo 19.0.20260702\python\python.exe' `
  'C:\Program Files\Odoo 19.0.20260702\server\odoo-bin' `
  -c 'C:\Program Files\Odoo 19.0.20260702\server\odoo.conf' `
  -d commercial_jaltest_db `
  --addons-path 'C:\Program Files\Odoo 19.0.20260702\server\odoo\addons,C:\OdooProjects\commercial_addons' `
  --http-port 8069
```

`-c odoo.conf` is there so the Postgres password is **never retyped or pasted** — Odoo
reads its own credentials. The documents carry `YOUR_DB_PASSWORD`, so a command that
takes `--db_password` on the line cannot be copy-pasted anyway.

### Office PC — tests (verified working, `20260702`)

```
& 'C:\Program Files\Odoo 19.0.20260702\python\python.exe' `
  'C:\Program Files\Odoo 19.0.20260702\server\odoo-bin' `
  -c 'C:\Program Files\Odoo 19.0.20260702\server\odoo.conf' `
  -d commercial_jaltest_db `
  --addons-path 'C:\Program Files\Odoo 19.0.20260702\server\odoo\addons,C:\OdooProjects\commercial_addons' `
  -u commercial_jaltest --test-enable --test-tags '/commercial_jaltest' `
  --stop-after-init --http-port 8099 --logfile <path>
```

Three things in that command are load-bearing:

- **PowerShell, never Git Bash** — Bash rewrites the leading slash of
  `/commercial_jaltest` and Odoo runs **0 tests** while still reporting
  `0 failed, 0 error(s)`. See *Tooling gotchas*.
- **`--http-port 8099`**, not 8069 — the dev server usually holds 8069, and this lets the
  test run coexist with it instead of failing to bind. (The *serving* process still has
  to be restarted to pick up changed Python; `-u` only updates the database.)
- **`--logfile`** — the console handler is cp1252 on this machine and a non-Latin-1
  character in a failure message raises `UnicodeEncodeError` inside the logger. A file
  handler avoids it. Add `--test-tags '/commercial_jaltest:ClassName.test_method'` to run
  one test.

Add `-u commercial_jaltest --stop-after-init --no-http` to upgrade without serving.

### Home PC — launch (verified working, `20260711`)

```
& 'C:\Program Files\Odoo 19.0.20260711\python\python.exe' `
  'C:\Program Files\Odoo 19.0.20260711\server\odoo-bin' `
  -c 'C:\Program Files\Odoo 19.0.20260711\server\odoo.conf' `
  -d commercial_jaltest_db `
  --addons-path 'C:\Program Files\Odoo 19.0.20260711\server\odoo\addons,C:\OdooProjects\commercial_addons' `
  --http-port 8069
```

### Home PC — tests (verified working, `20260711`)

```
& 'C:\Program Files\Odoo 19.0.20260711\python\python.exe' `
  'C:\Program Files\Odoo 19.0.20260711\server\odoo-bin' `
  -c 'C:\Program Files\Odoo 19.0.20260711\server\odoo.conf' `
  -d commercial_jaltest_db `
  --addons-path 'C:\Program Files\Odoo 19.0.20260711\server\odoo\addons,C:\OdooProjects\commercial_addons' `
  -u commercial_jaltest --test-enable --test-tags '/commercial_jaltest' `
  --stop-after-init --http-port 8099 --logfile <path>
```

**Both blocks are recorded because both were run, and neither is derivable from the
other by eye.** The only difference is the build number in three paths — which is exactly
why substituting by hand is a bad idea: it looks trivial, it is silent when wrong, and
`odoo-bin` from one build against another build's `odoo.conf` fails in ways that read
like a code problem. Everything else — `-c`, port 8099, `--logfile`, PowerShell only —
is identical and load-bearing on both machines for the reasons listed above. Check which
PC you are on first (`Get-ChildItem 'C:\Program Files\' -Filter 'Odoo*' -Directory`) and
copy the matching block whole.

### Which process is actually serving 8069

**`Get-NetTCPConnection -LocalPort 8069 -State Listen` returns a single row even when
several processes hold the port, and which one it returns varies between calls** — it
said one PID, then another, then the first again on three consecutive samples. Werkzeug
sets `SO_REUSEADDR`, so on Windows a second Odoo binds 8069 **alongside** the first
instead of failing with "address in use", and neither notices. Always verify with
`netstat -ano | findstr :8069`, which lists every holder.

Two live instances on one database is not cosmetic: `ir_cron` runs twice, only the one
started with `--logfile` leaves a readable trace, and which instance answers a given
request is not deterministic. Killing "the server" then leaves the other one answering —
**which makes a code change look like it did not take**, the same symptom as the stale
Python in *Tooling gotchas*, from a different cause.

### After a `git pull` that brings a schema change, run `-u` on that machine

**A column travels as code, not as data.** A pull brings the field definition; the
database on that side still has no column until `-u commercial_jaltest` runs there and
the ORM reflects the field. Until then the module is loaded against a table that is
missing the column, and the failure is not subtle: the first read raises
`UndefinedColumn` and the user gets a **500 page**, not a degraded screen.

This has now bitten twice — first with `prospect_date`, then with `contact_full_name` —
so it is a step in the routine, not a thing to remember:

```
git pull
… odoo-bin -c "…\odoo.conf" -d commercial_jaltest_db -u commercial_jaltest ^
  --addons-path "…" --stop-after-init --no-http
```

then restart the serving process (a running server keeps the old Python in memory — see
*Tooling gotchas*). Both machines need this independently; neither one's `-u` helps the
other. The tell that you need it is a schema-touching commit in the pull — a new or
removed field, which is also exactly when the manifest version must have been bumped.

**Bump the manifest version on any change that adds or removes a field.** A migration
directory only runs when `installed_version < dir_version <= manifest_version`. Six
directories exist under `migrations/` (seven scripts — `19.0.3.0.0` ships a pair), in two
families: the `pre-` ones **rescue** data
the registry update is about to drop, the `post-` ones **fill or align** what it has just
created. Picking the wrong family is not a style error — see `state_since` below, where a
`pre-` script would have crashed on a column that did not exist yet.

### Credentials, and what the history already contains

The Postgres password is a localhost development credential on role `odoo`, and it is
**not** being rotated. Rotation was considered and rejected: the same string is the
`POSTGRES_PASSWORD` of the two container databases under `C:\OdooProjects\docker-odoo`
and `docker-odoo-v2`, which run their own `postgres:17` instances, so rotating the
Windows role would not have made the string dead anywhere — only broken this machine
for an afternoon.

Know what that implies before pushing: **18 commits carry the password in their tree**,
from `23f65bc` (where the docs were added) to `569cfb6` — out of 29 on `main` today.
`e7ccd75` replaced it with `YOUR_DB_PASSWORD` in both documents, which fixes the files
and not the history. A private remote is acceptable; a public one is not.

**That rule is satisfied, by design and not by luck.** `origin` is
`https://github.com/abouelaecha/commercial-jaltest`, and it is **private**. It was
created public by mistake and switched to private in the browser **before anything was
pushed**; the commits were then force-pushed, overwriting GitHub's own initial commit.
The password-bearing history has therefore never been on a public remote. This machine's
working copy came from cloning that repository.

Two consequences worth holding on to: the repository **must stay private** for as long as
that history exists — making it public republishes 18 commits' worth of the credential —
and the history is force-pushed, so `git pull` on the other machine can need
`--force-with-lease` handling rather than a clean fast-forward.

Role `odoo` owns `commercial_jaltest_db`, `commercial_jaltest_fresh` **and** `odoo` —
the database the unrelated `jaltest_service` lives in, so anything done to that role hits
both projects. `pg_hba.conf` is `scram-sha-256` throughout, and `openpg` is a separate
superuser, so a lost `odoo` password is always recoverable.

## Odoo 19 API — which build the line numbers describe

**The table below was verified against `19.0.20260711` — the home PC's build.** It is
**not** the build installed on the office PC, which runs `20260702`. Nine days of commits
separate them, and a line number is exactly the kind of thing that moves. Treat every
reference as *correct for 20260711, plausible elsewhere*, and **re-read the file before
relying on any of them on a different machine.** The behaviour has held everywhere it was
re-checked; only the line numbers are at risk.

**Confirmed by hand on `20260702`** (read on that build, line numbers matched):

- `ir_asset.py:366-367` — the attachment-URL branch. Note `364` is a *different* branch
  (`EXTERNAL_ASSET`); the poisoning one that sets `full_path=None` is 367.
- `views/utils.js:157-167` (`getActiveActions`), `:164-165` (`duplicate` derives from
  `create`), `:236` (`display` defaults to `"selection"`)
- `views/view.js:190`, `:338-342` — a `{'create': False}` context is written onto the arch
- `list_arch_parser.js:159-164`; `list_controller.xml:18-33 / 44-61 / 63-80`;
  `list_controller.js:498`
- `dynamic_list.js:32`; `relational_model/utils.js:343-351` (`getBasicEvalContext`)
- `x2many_field.js:56,60,67`; `relational_utils.js:90-138`
- `view_button.js:85 / 101-108`; `view_button.xml:6,9,17`;
  `multi_record_view_button.js:6-25`
- `action_service.js:397`, `:418-456` (**`:442`**, the `action.views.map()` crash),
  `:1296-1323` (**`:1318-1320`**), `:1420-1434`, `:1436`, `:1454-1491` (`:1457`),
  `:1508-1546` (`:1526-1546`)
- `client_actions.js:23` (`return params.next`)
- `py.js:54-62`; `py_interpreter.js:385`
- `web/controllers/dataset.py:34-41`; `action.py:59`; `utils.py:23-47` and `:104-133`
  (`clean_action` / `generate_views`)
- `ir_actions.py:1013-1017` (`_run_action_code_multi`), `:1151-1180` (`run`)
- `ir_model.py:2629-2651` (`_process_end`); `modules/loading.py:59`, `:522-523`
- `orm/models.py:5954-5978` (`sudo` — "does not change the current user"),
  `:3137-3160` (`_init_column`)
- `ir_rule.py:25` (`groups`), `:27-30` (`perm_*`), `:161-173` (group rules OR, then AND
  with global)
- `res_users.py:257` (`group_ids`, not `groups_id`)

**Everything else in the table is unverified on `20260702`.** That includes
`orm/models.py:1861` (`_read_group`), `res_groups.py:17/36/69`,
`res_groups_privilege.py:5`, `ir_model.py:2081`, `ir_ui_view.py:538`,
`ir_actions.py:329` and `:661`, `badge_field.js`, `form_controller.js:150/628/704`,
`view_compiler.js:275-295`, `views/utils.js:56-68`, `ir.binary._get_stream_from()`, the
kanban `t-name="card"` rule, the translated-jsonb specifics, and **all** of the SCSS and
form-layout references used by *The deal form layout* and *Field borders* — those two
sections were written on the home PC and none of their line numbers has been rechecked
here.

| Topic | Rule |
|---|---|
| `_read_group` | `read_group` is gone. Signature `orm/models.py:1861`. Returns a **list of tuples**, not dicts. Many2one groupby keys come back as **recordsets**, so `dict(...)` gives `{recordset: value}` — index it with the record, not the id. With an empty `groupby` it returns exactly one row. |
| Group categories | `res.groups.category_id` is replaced by `privilege_id` → `res.groups.privilege` (`res_groups.py:36`, model at `res_groups_privilege.py:5`). |
| `res.groups` members | The field is `user_ids` (`res_groups.py:17`), not `users`. `implied_ids` is unchanged (`res_groups.py:69`). |
| `ir.rule` groups | Still `groups` (`ir_rule.py:25`) — **not** renamed. Don't "fix" it. |
| `ir.model.access` | Still `group_id` (`ir_model.py:2081`). CSV header stays `group_id:id`. |
| A new field's `default=` | **`_init_column` (`orm/models.py:3137-3160`) backfills existing rows during the registry update**: `UPDATE … SET col = <default> WHERE col IS NULL`. So a new field with a default is *never* NULL on an upgraded database, and any migration guarded by `IS NULL` finds nothing to do. Verified on `20260702`. See *`state_since`* below — this is the trap that would have silently voided its backfill. |
| `_sql_constraints` | **Gone, and it fails silently.** `orm/model_classes.py:162-163` logs `Model attribute '_sql_constraints' is no longer supported` and moves on — the constraint is simply never created. Use `models.Constraint('UNIQUE(code)', "message")` as a class attribute (`orm/table_objects.py:79`; `models.UniqueIndex` at `:185`). Core examples: `ir_model.py:310`, `:649-651`. Verified on `20260711`. |
| `ir.ui.view` groups | The record field is `group_ids`, and `_check_groups` (`ir_ui_view.py:538`) **forbids it on an inherited view in extension mode**. Restrict with `groups=` attributes inside the arch instead. |
| `ir.actions.server` groups | The field is **`group_ids`** (`ir_actions.py:661`), not the pre-19 `groups_id`. `ir.actions.act_window` has its own at `:329`. |
| List header buttons | `<header><button …/></header>` inside `<list>` needs **`display="always"`**; the default is `"selection"` (`views/utils.js:236`), which hides the button until rows are ticked. |
| `BadgeField` | Has **no edit mode** (`views/fields/badge/badge_field.js`) — it renders a span. A `widget="badge"` column in an `editable` list cannot be corrected inline. Use `decoration-*` for colour when the cell must stay editable. |
| Translated fields | Stored as **jsonb containing only the installed languages**. `res_country.name` is `{'en_US': 'Belgium'}` on an English-only database, so a French name matches nothing. Read the jsonb directly to index every translation. |
| Kanban templates | `<t t-name="card">`, not `t-name="kanban-box"`. Use `<footer>` for the bottom row. |
| Chatter | `<chatter/>` as a direct child of `<form>`, after `</sheet>` — **except on the deal form**, see below. |
| Chatter placement | Not an attribute, not a user preference. `mailLayout()` (`mail/.../chatter/web/form_renderer.js`) returns `SIDE_CHATTER` once `uiService.size >= SIZES.XXL`, i.e. **window ≥ 1400 px** (`MEDIAS_BREAKPOINTS[5]`), otherwise `BOTTOM_CHATTER`. The only view-level override is to put `<chatter/>` **inside `<sheet>`**: `form_compiler.js` then returns early ("if chatter is inside sheet, keep it there") before any layout gating, so it stays under the notebook at every width. `<chatter/>` does accept `reload_on_post`, `reload_on_attachment`, `reload_on_activity`, `reload_on_follower` and `open_attachments`, but none affects placement. |
| Search views | `<group>` takes **no** `string=` — `search_view.rng` rejects it. Form views are not RNG-validated, so it is allowed there; the asymmetry is real. |
| List views | `<list>`, not `<tree>`. Hidden columns use `column_invisible`, not `invisible`. |
| `implied_ids` in data | Use `(6, 0, [...])`, **not** `(4, ...)` — see below. |
| `ir.binary._get_stream_from()` | Only works inside an HTTP request; it reaches `request.db` and otherwise raises `RuntimeError: object is not bound`. In tests, read the `ir.attachment` directly. |
| Field labels | Two fields on one model may not share a `string=` — Odoo warns at load. |
| XML comments | Cannot contain `--`. `<!-- ---- Étape 1 ---- -->` is not well-formed; use the `<!-- ==== -->` banner style. |
| `display_notification` | `displayNotificationAction` ends with `return params.next` (`webclient/actions/client_actions.js:23`), so a notification can chain straight into a follow-up action. |
| Buttons always save first | `beforeExecuteActionButton` (`form_controller.js:628`) calls `record.save()` **before** the method runs, for every button where `special !== "cancel"`. A `type="object"` button therefore can never discard. |
| `special="cancel"` outside a dialog | A **no-op**. The else branch calls `this.props.onDiscard`, which is `optional: true` (`:150`) and supplied only by dialogs — never by the full-page form view. It neither discards nor navigates. |
| `act_window_close` outside a dialog | Also a no-op: `_executeCloseAction` (`action_service.js:1436`) either removes a dialog or calls `params.onClose`, and a plain form button has neither. To leave a form, return a real `ir.actions.act_window`. |
| `<header>` renders even when empty | `compileHeader` (`form_compiler.js:441`) emits `div.o_form_statusbar … py-2`, so a header whose buttons are all filtered out leaves a grey bar. Put `groups=` / `invisible=` on the `<header>` itself — `compileNode` applies `invisible` to any node (`view_compiler.js:275-295`). |
| Field borders at rest | Odoo never removes them, it paints them transparent: `… .o_input:not(:hover):not(:focus) { --o-input-border-color: transparent }` (`form_controller.scss:187-189`), over the value from `fields.scss:27`. The supported switch is the `o_field_highlight` class — documented at `fields.scss:5-11`, applied by core through the arch `class` attribute on its own settings view (`settings_form_view.xml:5`). |
| Sheet horizontal padding | `--formView-sheet-padding-x` is **not constant**: `1rem`, then `1.5rem` from `lg`, then `1rem` again from `xxl` (`form_controller.scss:250/269/274`). Never hardcode a rem against it. |

### Two traps that fail silently — read before editing data files

**Assets.** `ir_asset._get_paths` (`ir_asset.py:366-367`): a **non-wildcard** path
matching no file on disk is assumed to be an attachment URL and appended to the bundle
with `full_path=None`. No exception, no warning, no traceback — SCSS compilation then
fails and the web client renders **blank on HTTP 200**. This cost the project a
debugging session before the rework.

There is now exactly **one** asset file, `static/src/scss/jaltest_form_layout.scss`.
The rule that made it safe, and that must be followed for any future one: **create the
file on disk, verify it is there, and only then add the manifest entry** — never the
reverse. After any asset change, measure the bundle before believing it works:
`bundle.files` must contain no entry whose `filename` is falsy, and `bundle.css_errors`
must be empty. **Never use a core SCSS variable in module SCSS** unless you have checked
it is in the bundle's scope — an undefined variable fails compilation, which is the
blank-client failure again. Write plain values with a comment pointing at the core
variable.

**`implied_ids` with `(4, ...)`.** Link-4 only ever *adds*. Removing a group from the
XML leaves it attached on an already-installed database — a fresh install looks correct
while the upgraded one silently keeps the old rights. This actually happened when
dropping the accounting group. Always `(6, 0, [...])`.

A related class of bug worth hunting generally: **XML that a fresh install renders
correctly but that leaves stale state on an upgraded database.** Verify on both.

**Removing a field really drops its column** (checked against `information_schema`).
Anything worth keeping must be copied in a `pre-` migration script *before* the registry
update.

## The deal form layout — one stylesheet, three decisions

`static/src/scss/jaltest_form_layout.scss` (`c4d3876`, `569cfb6`) is scoped entirely
under `.o_jaltest_full_width`, a class on the deal form's `<form>` tag.
`computeViewClassName` (`views/utils.js:56-68`) merges the arch `class` onto the same
element as `o_form_view`, so specificity alone beats core. There is no `!important` in
the file; needing one would mean the selector is wrong.

**Block 1 — centred sheet.** Core caps `.o_form_sheet_bg` at 1400 px
(`form_controller.scss:239`, `form.variables.scss:4`) but pairs it with `margin-right:
auto` only — "Always align to le left" — so the sheet sits hard left with grey on one
side. `margin-left: auto` centres it. The grey is not painted by the sheet: it is
`.o_web_client` (`webclient/webclient.scss:26`) showing through.

**Block 2 — one scrollbar.** The inner scroller is
`.o_form_view.o_xxl_form_view .o_form_sheet_bg { overflow: auto }`
(`form_controller.scss:1103`), the class added by JS at `form_controller.js:704` at
`SIZES.XXL` = 1400 px. It exists so the sheet can scroll beside a *side* chatter; with
the chatter inside the sheet there is no side column, so `overflow: visible` hands
scrolling back to `.o_content` (`webclient_layout.scss:72-75`). The width cap and the
overflow are **independent** rules that merely surface at the same viewport width —
which is why the centred sheet and the single scrollbar can coexist.

**Block 3 — the chatter as a band.** Four findings worth not rediscovering:

- `<chatter/>` is a **child of `<sheet>`**, so `form_compiler.js` returns early at
  **lines 71-73** and the wrapper gets **no layout class at all** — neither
  `mt-4 mt-md-0` nor `o-aside`, both only set at line 111, after the return. That missing
  `mt-4` is why there was no separation from the fields above.
- **`o-aside` is structurally unreachable** for an in-sheet chatter: `isChatterAside` is
  hard-coded `"false"` at **line 67**, before the return. `:not(.o-aside)` here is dead
  code.
- The band escapes the sheet padding with a negative margin, the technique core uses for
  `.o-isInFormSheetBg` (`form_compiler.js:88`, values at
  `mail/.../form_renderer.scss:19-22`). Core cancels `--formView-sheetBg-padding-x`
  because its chatter is appended into `.o_form_sheet_bg`; ours must cancel
  **`--formView-sheet-padding-x`**, which varies per breakpoint — see the table.
- **`width: auto` is load-bearing.** Core sets `width: 100%`, and negative margins
  against an explicit width *shift* an over-constrained box instead of widening it. That
  is precisely why core adds `w-auto` alongside `o-isInFormSheetBg`.

**Moving the chatter out of `<sheet>` is not an option** here: it hands placement back to
`mailLayout()`, which returns `SIDE_CHATTER` above 1400 px and gives the component its
own `overflow-auto` (`chatter.xml:5`) — a second scrollbar.

## Field borders: core's switch, not CSS

Commit `573f77a`. Editable inputs showed no border at rest; the fix is one word in the
arch — `class="o_jaltest_full_width o_field_highlight"` — and no stylesheet at all.

A SCSS version was written and discarded: ~25 lines reimplementing **six** core
rule-sets (`form_controller.scss:187`, `fields.scss:9`, `many2one_field.scss:1`,
`many2many_tags_field.scss:70`, `selection_field.scss:5`,
`html_editor.backend.scss:50`), each of which would drift the next time Odoo touched it.

Accepted side effects: many2one keeps its external-link and dropdown buttons visible
instead of revealing them on hover, and the selection caret stays visible. The tags and
html-editor rules have no target here — no m2m tags field, and `jaltest_needs` /
`closing_note` are `fields.Text`. **If either ever becomes `fields.Html`, revisit**:
`html_editor.backend.scss:50-60` will stop giving `.note-editable` its border reset.
Date fields keep their hover-only calendar button (`form_controller.scss:191-200` does
not gate it on the class); chasing that with CSS was rejected.

Readonly fields are untouched throughout: `char_field.xml`, `selection_field.xml` and
`many2one.xml` all render a `<span>` or a link when readonly, so they carry neither
`.o_input` nor the button wrappers.

## Conventions in this codebase — match them

- **All user-facing strings are French**, wrapped in `_()`. There is no `i18n/`
  directory and no `.pot`; strings are French literals in source.
- **Comments are French** and explain *why*, not *what* — they typically record a trap
  that was hit, often with an `odoo/…py:line` reference. Keep that style. Do not add
  narration comments.
- File header on every Python file: `# Part of the Commercial Jaltest project.`
- Section separators: `# ---…---` blocks in Python, `<!-- ===…=== -->` in XML.
- Sequences via `ir.sequence` with `company_id = False`, codes `commercial_jaltest.demo`
  and `commercial_jaltest.deal`.
- The two business models carry `_inherit = ['mail.thread', 'mail.activity.mixin']`,
  tracked fields and a `<chatter/>`. The import wizard is a `TransientModel` and does
  not.
- **`.claude/` is git-ignored by the repository**, not by a machine-local file. It was
  previously excluded only by `C:\Users\Hamza/.config/git/ignore`, which does not exist
  on the other PC this project moves between — a clone there would have shown
  `settings.local.json` as untracked, and that file quotes whole approved commands,
  password included. The rule now travels with the repo.
- **Nothing under `.claude/` crosses machines, and that is the point of these two
  documents.** Because it is ignored, a `git pull` on the other PC brings the code and
  brings `CLAUDE.md` and `HANDOVER.md` — and brings **no session history, no transcript
  and no `settings.local.json`**. A session on the far side starts from zero context.
  So anything learned that the next session will need has to be written into one of
  these two files or it is lost at the next machine switch; there is no other channel.
  That is deliberate — `settings.local.json` quotes approved commands verbatim, password
  included, and must not travel.

## Design invariants — do not break these

- **`_advance_to()` never moves state backwards.** This is what makes every workflow
  button idempotent — a double click is a no-op, not a rewrite. If you add a state, add
  it to both `DEAL_STATES` and `_check_required_documents`.
- **Document rules are enforced twice, on purpose.** The buttons raise `UserError` for a
  good message; `_check_required_documents` (`@api.constrains`) re-checks on every write
  so RPC, imports and server actions cannot skip a documentary step. No `signed` without
  the signed quotation PDF; no `done` without the invoice PDF.
- **Deleting a calendar event must never delete a demonstration.** `calendar_event_id`
  is `ondelete='set null'` and is always read through `_get_live_calendar_event()`.
- **`commercial_stage` has no default, deliberately.** With one, every supplier, employee
  contact and the company itself would appear in the Prospects menu.
- **Demo scheduling is driven from the ORM side**, not from the view. Keep
  `_schedule_requested_demo` wired to `demo_requested` in `res_partner`'s `create` and
  `write`. Since `19.0.6.0.0` both it and `_drop_untouched_requested_demo` return early
  under `jaltest_deal_demo_flow` — the deal form owns its own flow. Guard **both** or the
  outcome depends on execution order. *(This invariant used to name
  `_check_demo_validation_rights`, which `19.0.4.0.0` deleted along with
  `demo_validated`; the line survived the deletion and was corrected on 3 August 2026.)*
- **Converting never demotes a client.** `client` means "has bought"; the deal's state
  says where the current sale stands. A renewal creates a new deal and leaves the stage
  alone.
- **Conversion skips only on an OPEN deal** (`state not in CLOSED_STATES`). A closed or
  cancelled deal must not block a new sale. **The guard that enforces this must read in
  `sudo()`** — see *A record rule can blind a guard* below; it is not an optimisation,
  it is the difference between the invariant holding and not.
- **Un-ticking `demo_requested` never deletes real work — on the PARTNER form.** There
  it still removes only an `auto_created`, `draft`, result-less, report-less
  demonstration. **On the deal form the rule is the opposite by design**: un-ticking
  deletes the current demonstration outright, and refuses with a `UserError` when it
  carries a result or a report. The two paths diverge on purpose — see
  *La démonstration en ligne sur le dossier*. Note an "empty" rich-text field is
  usually `<p><br></p>`, not `''`.
- **The import writes nothing before confirmation**, and the write is a single
  `create()` — one transaction, no `cr.commit()` anywhere.
- **The six sections, their order and their visibility are asserted by a test.** They
  were tabs until `19.0.9.0.0`; the `<notebook>` is gone and each is now a named
  `<div>` shown only at its own stage — see *Le formulaire du dossier n'a plus
  d'onglets*. Do not reorder them: that is the screen the user works in all day.

  | # | `name=` | shown when |
  |---|---|---|
  | 1 | `deal_jaltest` | `contact`, and also `prospect` / `cancel` |
  | 2 | `deal_demo` | `demo` |
  | 3 | `deal_quotation` | `quotation` |
  | 4 | `deal_signed_quotation` | `signed` (labelled *Bon de commande*) |
  | 5 | `deal_invoice` | `invoiced` |
  | 6 | `deal_closing` | `done` |

  The `name=` column is the stable one; line numbers move on every edit to the arch
  and are no longer tracked here. *Annuler* sits **outside** `deal_closing`.

  `test_tab_order_and_content` reads the arch through `get_view()` and is green: it
  asserts no `<notebook>` survives, the six `name=` in order, **each `invisible=`
  expression verbatim**, and that every state key quoted exists on the Selection. The
  browser test `test_pdf_viewer_renders_in_browser` still compares
  `.o_notebook .nav-link` labels and is **skipped** here for want of
  `websocket-client` — it is stale against the tabless form and will need rewriting
  the day that dependency exists.
- **Batch, never per-row.** Both the import and the bulk conversion build their lookup
  indexes once. A per-row `search()` turned out to be O(rows × partners) once already.

### A record rule can blind a guard — the failure class, not just the bug

This one cost the project its longest-standing false invariant, and the shape of it will
recur anywhere a check asks "does one already exist?".

**A uniqueness check that reads in the user's own scope returns "nothing found" when the
record exists but is hidden from that user, and then happily creates the duplicate.**
Here, `commercial_deal_rule_personal` limits a commercial user to
`user_id = self` or `user_id = False`. Salesperson A converting a partner whose open deal
belongs to B saw an empty `_read_group`, concluded the partner was free, and opened a
second deal. The rule was doing exactly its job; the guard was asking the wrong question.

**Why it survived the whole project undetected:** `commercial_security.xml:37` puts
`base.user_root` **and** `base.user_admin` in `group_commercial_manager`, which carries
`commercial_deal_rule_all`. Every automated test, and every manual click during the
end-to-end measurements in `HANDOVER.md`, ran as someone who sees every deal. The guard
was never once exercised by a user it could fail for. **Testing a permission-shaped or
visibility-shaped invariant as admin proves nothing** — the same lesson as the
`res.partner` ACL finding, arrived at from the opposite direction.

**The asymmetry is deliberate. Do not tidy one to match the other.**

| call | mode | why |
|---|---|---|
| the uniqueness `_read_group` in `action_convert_to_contact` | **`sudo()`** | it must see deals the user cannot, or it cannot answer "does this partner already have one?" |
| the `_read_group` inside `_check_single_open_deal` | **`sudo()`** | same question, same blindness; without it the backstop lets through precisely what it exists to stop |
| the reporting `search` in `_notify_conversion` | **no `sudo()`** | it feeds the screen. The report says a deal exists; it does not say whose, and the list must not show more than the message does |

Both sudos are **read-only and stop at the single query**. The `create` and the partner
`write` in the conversion stay under the user's real rights. Widening the sudo to the
method would also unscope the reporting search and change what the user is shown — the
blast radius of this fix is exactly two `_read_group` calls, and it should stay that way.

**Enforced twice, like the document rules.** The conversion is the primary mechanism and
reports gracefully — ignoring, counting, and naming the reason. `_check_single_open_deal`
(`@api.constrains`) is the floor beneath RPC, import, shell and server actions, and
raises only where the graceful path was bypassed. Same division as
`_check_required_documents`.

**`CLOSED_STATES` lives in `commercial_deal.py` and is imported by `res_partner.py`, on
purpose.** The conversion's guard and the uniqueness constraint must agree on what
"closed" means. Inlining the tuple back into either file means a future closing state has
to be remembered in two places, and the one that is forgotten fails silently — a deal
that should block a new sale stops blocking it, with no error anywhere.

**`test_b_deal_is_invisible_to_a` is a premise pin, not a feature test.** It asserts that
A genuinely cannot see B's deal. It looks redundant next to the real test and it is not:
if the record rule is ever loosened, that assertion fails loudly, whereas
`test_a_cannot_open_a_second_deal_on_b_partner` would quietly keep passing while testing
nothing at all. **Do not delete it as duplicated setup.** Note also that both tests need
`base.group_partner_manager` alongside the commercial group, or they die in `AccessError`
before reaching any assertion — see *`res.partner` rights* below.

## `res.partner` rights: the fix, and the rule that must travel with it

Two things were found together here. The second is the one that will bite a future
session, so read it before touching `security/`.

**The module was unusable by the people it is for.** `group_commercial_user` implies only
`base.group_user`, whose `ir.model.access` on `res.partner` is **`r=1 w=0 c=0 u=0`**.
Every step of the documented workflow writes or creates partners — the import creates
them (`prospect_import.py:716`), the Prospects list is `editable="bottom"` on
`prospect_status`, the conversion writes `commercial_stage` (`res_partner.py:398`), and
`action_create_secondary_contact` creates a child partner. All of it failed with
`AccessError` for a salesperson given only the Jaltest group, exactly as `HANDOVER.md`
step 4 prescribes. Nothing was damaged — the request rolls back whole — the module just
did not work.

**Why nobody noticed:** `commercial_security.xml:37` puts `base.user_root` *and*
`base.user_admin` in `group_commercial_manager`. Admin also holds
`base.group_partner_manager`. So every test, and every end-to-end measurement in
`HANDOVER.md`, ran as someone with full contact rights. **A test that runs as admin
proves nothing about permissions.** `tests/test_salesperson_workflow.py` now runs as a
user holding `group_commercial_user` and nothing else.

The fix is one ACL row (`read`/`write`/`create`, **never `unlink`** —
`commercial_deal.partner_id` is `ondelete='cascade'`, so deleting a partner silently
takes its dossiers with it) plus **two** `ir.rule` records.

### The counterweight rule — do not delete it as redundant

`commercial_partner_rule_contact_manager` looks pointless: a permissive
`[(1, '=', 1)]` rule that appears to grant nothing. It is load-bearing.

- **Group rules combine with OR** (`ir_rule.py:170-173`:
  `global_domains.append(Domain.OR(group_domains))` then `Domain.AND(global_domains)`).
- No other `res.partner` **group** rule reaches these users — verified against the
  database: only a global company rule and a portal/public one. So a restrictive rule on
  `group_commercial_user` becomes the **sole write domain for everyone holding that
  group**.
- `group_commercial_manager` **implies** `group_commercial_user`
  (`commercial_security.xml:35`), and `commercial_security.xml:37` puts **`base.user_admin`
  in the manager group**. The restriction therefore reaches the administrator.
- **`base.user_root` (uid 1) is superuser and bypasses record rules entirely;
  `base.user_admin` (uid 2) is not.** That distinction is the whole reason this bites —
  testing as `user_root` would show nothing wrong.
- Without the permissive counterweight, **installing this module removes the
  administrator's ability to edit a supplier from Contacts** — a regression in an
  unrelated app caused by a fix to this one.

### The scoping boundary, and why it holds

`commercial_partner_rule_pipeline` confines writes to
`commercial_stage != False` **or** `parent_id.commercial_stage != False` (the second
branch is for secondary contacts, which are created with a `parent_id` and no stage of
their own).

That boundary works **because `commercial_stage` has no default** — the same invariant
recorded below under *Design invariants*, kept so that suppliers, employee contacts and
the company itself never appear in the Prospects menu. The same fact keeps them out of
reach of a salesperson's write. **If a default is ever added to `commercial_stage`, this
rule silently opens up to the whole database.** The two are linked; change neither
alone.

`perm_read` is **False** on both rules, deliberately: reading was already global via
`base.group_user`, and restricting it would break the interface far outside this module.

Left as they are, on purpose: read stays global; field-level scoping is not expressible
in `ir.rule` (a salesperson can edit *every* field of a pipeline partner, VAT and bank
details included); and writes are **not** scoped by owner — that would stop one
salesperson qualifying another's prospect, which is a workflow change, not an access fix.

Both records sit **outside** the `noupdate` block. They are module security rules and
must be reapplied on every `-u`; inside `noupdate`, correcting a domain that turned out
too wide would never reach an installed database.

## The Prospects list and `contact_full_name`

**`name` holds the company.** The import creates prospects with `is_company=True`
(`prospect_import.py`), so `name` is the raison sociale — "Garage Amrani", not a person.
There was no field for the person to call, which is why the list could not show both
*Entreprise* and *Nom complet* without printing the same value twice. Core's
`complete_name` is no help either: for a company with no parent it equals `name`.

**Why `contact_full_name` and not the two obvious alternatives.**

- **Not `contact_name`** — that is what `crm.lead`, `event.booth` and
  `event.booth.registration` call a related-but-different concept. `res.partner` itself
  is free of it, so there is no technical clash; the objection is that a reader who
  knows Odoo will assume it means the CRM thing.
- **Not `secondary_contact_id`** — that already exists here and is a **linked
  `res.partner` record**, with its own function, phone and email. This new field is free
  text off a spreadsheet. Two things that both mean "the contact" need names that say
  which is which.
- **No duplicate-label risk.** Core's `complete_name` (`base/models/res_partner.py:214`)
  is declared without an explicit `string=`, so its source label is `"Complete Name"`.
  The warning at `ir_model.py:1209-1216` compares `field.string` across a model's own
  fields and never reads a view, so `"Nom complet"` is free.

### `'contact'` is deliberately **not** an import alias

The accepted spellings are `nom complet`, `nom du contact`, `interlocuteur`,
`personne a contacter`, `nom et prenom`, `prenom et nom`, `contact person`.

**`contact` alone was considered and rejected.** A column headed "Contact" holds a phone
number or an email at least as often as a name, and mapping it would write a phone number
into a person's name **silently**. The asymmetry is the whole argument: an unrecognised
header is *visible* — the preview lists it under "Colonnes ignorées", before anything is
written — whereas a wrong mapping produces a clean-looking import with corrupt data. A
silent mismap is worse than an unrecognised header. Don't add it back; the code says so
too.

Header matching is an **exact lookup on the normalised header**, not a substring search,
so these keys cannot bleed into `nom` → `name` or `date de contact` → `prospect_date`.

### The relabels are `string=` on the arch, and only there

*Entreprise*, *Téléphone*, *Pays*, *Intérêts*, *État* are `string=` attributes on the
field nodes of **this list**. Changing `field.string` on the model would relabel the same
fields on the deal form, in the search view, in the import preview and in exports.

**"Phone" and "Country" show in English because the French language pack is not
installed** — the same gap that makes `res_country.name` a jsonb of only `en_US` and
forces the `COUNTRY_FR` fallback table (see the translated-fields row in the API table).
Installing the pack fixes those labels globally. **These overrides still win here after
it is installed**, which is worth knowing if a label ever looks stuck: the arch beats the
field.

`social_source` lost its column but not its field — it is still on the form, still in the
import, and the *Type / Réseau social* group-by in the search view still works, because a
`group_by` reads a field rather than requiring a visible column.

### The rejected-rows workbook adapts for free

`_build_rejected_workbook` builds its headers from **`result['header_row']`** — the
uploaded file's own header row — plus `"Motif"`. It echoes whatever the user sent, so a
new column needs no change there. Only `TEMPLATE_HEADERS` (the downloadable blank model)
had to gain "Nom complet".

## Intérêts: a Many2many now, and the two traps on the way there

**`jaltest_license_type` no longer exists.** As of `19.0.3.0.0` the field is
**`res_partner.jaltest_interest_ids`**, a Many2many to **`jaltest.interest`** — a
catalogue model seeded with CV / AGV / OHW / MHE / MARINE / UNIVERSITY in
`data/jaltest_interest_data.xml`. Adding a gamme is now a record, not a code change
followed by a migration.

**Why it changed:** the customer's file puts several gammes in one cell
(`JALTEST CV, JALTEST OHW, JALTEST MHE` — 34 rows of 498). A Selection can structurally
hold one. The intermediate state, a Selection whose keys were the six gammes, lived for
exactly one commit (`6942145`); the history below is kept because both migrations still
run on any database that skipped a version.

**Keys were lowercase, labels carried the catalogue's casing.** That was not decoration:
it kept `agv`, `ohw` and `marine` *identical* through the `19.0.2.13.0` rename, so that
migration rewrote 6 records instead of 15. The same codes are now the `code` field on
`jaltest.interest`, and the same reasoning applies — **`code` is what the import and the
migrations compare; `name` is free to be renamed.**

**Removing a value from a Selection removes neither the column nor its contents.** There
is no CHECK constraint — the string `trucks` simply stays in the varchar. The form then
renders **blank** (the widget finds no matching option) and the next write that includes
the field raises `Wrong value for res.partner.jaltest_license_type: 'trucks'`. Invisible
in the UI, fatal later, on someone else's save. **Any change to a Selection's keys needs
a migration, exactly like a removed field does** — the failure is quieter, not smaller.

`migrations/19.0.2.13.0/post-migrate-license-types.py` is **`post-`, unlike the two
older scripts**, and deliberately so: nothing is being dropped here, so there is no race
with the registry update. Its job is to align stored values with the new list, which
belongs *after* the registry knows that list. It ends with a `SELECT` that warns about
any surviving out-of-list value, so a surprise cannot pass silently.

For `full` — one record, Société Tazi Diagnostic — the value was cleared and
`Ancienne licence : Full (catégorie supprimée)` appended to `jaltest_needs`. Same
technique as the `19.0.2.1.0` script: no category is invented, the fact stays readable,
the salesperson re-picks. **Do not touch `LICENSE_LABELS` in `19.0.2.1.0`** — it maps
*pre-2.1.0* legacy values and is frozen history.

### Removing the field really drops the column — the pre/post pair proves it

`19.0.3.0.0` ships **two** scripts, and the split is not stylistic:

- `pre-migrate-stash-licences.py` copies `id, jaltest_license_type` into
  `commercial_jaltest_licence_backup`. At that moment the `jaltest.interest` model does
  not exist, the catalogue data file has not loaded, and the relation table has not been
  created — so there is nowhere to put the values *except* a buffer table.
- `post-migrate-licences-to-interests.py` resolves each code through **`ir_model_data`
  by xml_id** (`interest_cv`…), inserts into `res_partner_jaltest_interest_rel`, warns
  about any code with no matching gamme, and drops the buffer.

Measured on the real database: **the old column was gone after the upgrade**, and all 15
values survived as 15 links. Without the stash they would have died with the column.

**The relation table is named explicitly on the field**
(`relation='res_partner_jaltest_interest_rel', column1='partner_id',
column2='interest_id'`). That is deliberate: a migration script has to write raw SQL
against that table, and guessing how Odoo would derive the name is exactly the kind of
silent mismatch that only shows up on someone else's database.

**A half-finished migration is diagnosable from the buffer table.** If
`commercial_jaltest_licence_backup` still exists, the post- script did not reach its
last statement and must be re-run. If it is absent, post- completed. This was used for
real after a power cut mid-run.

### `get_or_create` is only safe because the preview announces it

The import creates gammes it has never seen (`TOOLS SELF-DEVELOPMENTS`, 2 rows in the
real file) — normally the silent-corruption pattern this module rejects everywhere else.
It is acceptable **only** because the wizard writes nothing before confirmation: the
preview prints *« Intérêts absents du catalogue, qui seront créés à la confirmation »*.
Auto-create behind a confirmation screen is a reviewed act; auto-create without one is a
junk generator. **If the preview step is ever removed or bypassed, this must go back to
noting and skipping.**

`_parse_file` stays a pure read — it records `interest_codes` and `interest_unknown` and
creates nothing. `_resolve_interests` runs from `action_import` only, and creates every
missing gamme in **one** `create()`, per the batch-never-per-row rule. Auto-created
gammes get `sequence = 90` so they sort below the catalogue instead of interleaving.

`jaltest.interest` carries `active` so a retired gamme can be archived: **`unlink` would
silently remove it from every partner that holds it.** ACL is `1,0,1,0` for
`group_commercial_user` — create yes, so the import works on the salesperson's own
rights and needs no `sudo`; write no, so nobody renames the catalogue from an import.

**`commercial_deal.jaltest_interest_ids` is `related`, not stored** — verified against
`information_schema`: no `licen%` column on `commercial_deal`. There is no second copy
to migrate, on this field or on any other related one.

### The `JALTEST ` prefix, and why stripping it is not fuzzy matching

The customer's real file writes `JALTEST CV`, `JALTEST OHW`, `JALTEST MHE`… A constant
prefix is stripped **before** the lookup (`prospect_import.py`, `LICENSE_PREFIX`), which
therefore stays an **exact** dict hit. This is not the substring matching that got
`contact` rejected as a header alias: removing a known literal prefix and then matching
exactly cannot mismap, and it spares six duplicate keys every time Jaltest names a
product. Every older spelling was kept and repointed — `trucks`, `camion`, `pl` all
resolve to `cv`, so old spreadsheets still import.

The same stripping runs per fragment inside `split_interests`, which cuts a cell on
`[,;/|\n]+`, normalises each piece, strips the prefix and dedupes while keeping the
file's order. An empty cell yields an empty list — never an exception.

**Multi-value is settled.** `test_multi_value_stays_empty_until_decided` — which pinned
the old empty-field behaviour precisely so that replacing it had to be deliberate — was
replaced by `test_multi_value_keeps_every_interest`. That is the pin doing its job, not
a test being discarded. Four more cover five gammes in one cell, mixed separators with a
repeat, an empty cell, and the auto-created gamme.

**The wizard only ever creates; it has no update path.** This is why fixing the aliases
did nothing for the rows already imported: re-running the same file classes them all as
duplicates on email/phone and creates zero. Backfilling an existing batch needs a
separate one-off script, not a re-import — and deleting the batch to re-import it is the
destruction of hundreds of records.

### `tools/backfill_interests.py`, and what it found

The script reads the original `.xlsx`, matches **existing** partners on email then phone,
and writes **only** `jaltest_interest_ids`. It creates no partner and deletes nothing.
It imports its parsing rules from the wizard itself (`split_interests`,
`LICENSE_ALIASES`, `HEADER_ALIASES`), so the backfill and the import cannot drift.
Defaults that matter: **simulation unless `--apply`**, partners that already carry
interests are left alone (`--overwrite` to change that), writes are **grouped by
identical interest-set** — 492 records went in as 3 writes — and it refuses to write on a
partner with no `commercial_stage` unless `--include-outside-pipeline`, so a row can
never land on a supplier.

**Two findings from the real run, both worth keeping:**

- **Restricting the match index to `import_batch != False` invents missing rows.** It
  made manually created contacts look absent. Widened to all partners, the classification
  (`from an import` / `manual, in pipeline` / `outside the pipeline`) is what keeps that
  safe. On the real file every match was `from an import` and none fell outside.
- **54 rows looked unmatched; all of them had been rejected at import time for
  *« Nom manquant »*.** The company name sat in the **Nom Complet** column and
  `Entreprise` was empty — `_parse_file` run read-only over the file is what proved it
  (55 rejections, 0 duplicates among them). Those rows held nearly every exotic gamme in
  the file, which is why the backfill produced only `cv` / `ohw` / `cv+ohw` until they
  were imported. **The fix was a corrected copy of the spreadsheet, never an edit of the
  original**, and the excluded rows were left with an empty `Entreprise` so the wizard
  rejected them on its own rules rather than being deleted from the file.

### The name falls back to « Nom complet », and says so

Since `19.0.3.1.0` a row with an empty `Entreprise` takes its `name` from
`contact_full_name` instead of being rejected. Three properties, each load-bearing:

- **Only when `Entreprise` is genuinely empty.** A present value is never replaced.
- **Rejection survives** — both empty still rejects, now as
  *« Entreprise et Nom complet manquants »*.
- **It is never silent.** The preview shows a warning band naming the rows, and the
  affected row carries a `via Nom complet` badge in the preview table. A rule that
  changes the name of a record has to be visible on the screen that authorises it —
  same reasoning as the auto-created gammes.

`contact_full_name` is **not** cleared when used as the name. If the value really was a
person, the information is still on the form; blanking it would destroy the only copy.

The column guard was relaxed to match: a file carrying **either** `Entreprise` **or**
`Nom complet` is accepted, since the name can now be derived per row. Demanding the
`Entreprise` column would reject a file the import can in fact read.

**Consequence worth knowing before re-importing an old file:** rows that this module
previously rejected are now valid. Re-running a file that was imported before this
change will create the rows it used to skip — which may be exactly what you want, or may
resurrect rows that were dropped on purpose. Read the preview counts first.

Measured end state: catalogue 6 → 15 gammes (9 created from the file, `sequence = 90`),
relation 116 → 624 links over 559 partners, `+508 / +492` exactly as the dry run
predicted. `cv` 42 → 383 and `ohw` 17 → 184; every other code untouched.

## Démonstration : une seule case, et elle déclenche (`19.0.4.0.0`)

**`demo_validated`, `demo_validation_date`, `demo_validated_by` et
`can_validate_demo` n'existent plus.** L'approbation modélisait un circuit absent de
cette organisation : seul le commercial utilise le module.

**Le déclencheur a été déplacé, pas supprimé.** `_schedule_requested_demo` (ex
`_schedule_validated_demo`) part maintenant de `demo_requested`. Cocher la case crée la
démonstration **et** son événement d'agenda ; la décocher retire une démonstration
`auto_created`, `draft`, sans résultat ni compte rendu — et rien d'autre. Le garde-fou
anti-doublon, le calcul « prochain jour ouvré à 10 h » et la reprise de l'adresse en
Lieu sont inchangés.

**Pourquoi déplacer plutôt que supprimer :** la suppression pure coûtait ~150 lignes de
modèle et **13 des 14 tests** du fichier ; le déplacement en a coûté ~60 et **1 test**
(celui qui épinglait la contrainte « valider sans demander »). Les 13 autres ont été
repointés (`unvalidating` → `unrequesting`), assertions inchangées, parce que ce qu'ils
vérifient — une démo et un événement apparaissent, décocher ne détruit jamais du travail
réel — est exactement ce qui est conservé.

**Mesuré avant de décider, et c'est ce qui a tranché :** 5 fiches portaient
`demo_validated`, toutes des données de test (2 saisies à la main, 3 issues de
`prospects_exemple.xlsx`) ; **aucun des 548 prospects réels** n'avait jamais demandé ni
validé de démonstration. Les 3 démos auto-créées étaient toutes restées `draft`, et les
2 seules démos menées à `done` avaient été créées à la main.

**Effet de bord à connaître : `demo_requested` n'est plus un drapeau inerte.** La cocher
écrit dans l'agenda. Sur une base où 553 fiches l'ont à `False`, la mise à jour ne
déclenche rien — la planification suit une écriture contenant le champ, jamais une mise
à jour de module.

## La démonstration en ligne sur le dossier (`19.0.6.0.0`)

L'onglet *Démonstration* n'est plus une liste : il porte le formulaire de **la**
démonstration en cours, plus un repliable en lecture seule pour les précédentes.

### Huit champs, aucun stocké

`current_demo_id`, les cinq saisissables — `demo_date_start`, `demo_duration`,
`demo_location`, `demo_contact_id`, `demo_notes` — et `previous_demo_ids` /
`previous_demo_count`. Aucun n'a de colonne : rien à reprendre, aucun script de
migration, mais la version est montée quand même (règle du dépôt : on monte dès
qu'un champ apparaît).

**« En cours » est une définition, pas une évidence** : parmi les démonstrations
en `draft` ou `confirmed`, la première à venir (`date_start >= now`) ; sinon la
dernière passée. **`cancel` et `done` ne sont jamais en cours** — une
démonstration terminée redeviendrait modifiable depuis le dossier, et
*Marquer comme réalisée* ne ferait plus rien basculer dans l'historique.

**Conséquence à connaître : la page n'accumule pas d'historique toute seule.**
Décocher supprime, donc le cycle cocher/décocher ne laisse rien derrière lui.
Les *Démonstrations précédentes* se remplissent de ce qui a été marqué réalisé,
ou créé depuis l'Agenda.

**Ni `related` ni stockés, et les deux écarts sont la raison d'être du montage.**
Un `related` n'a rien où écrire tant que la démonstration n'existe pas, or
l'écran doit proposer des valeurs *avant* toute création. Stockés, ils
dupliqueraient la démonstration dans le dossier. D'où : calculés,
`readonly=False`, et **un seul inverse partagé par les cinq** — Odoo l'appelle
alors une fois par enregistrement, avec les cinq valeurs en cache, au lieu de
cinq écritures successives sur la même démonstration.

**Le chemin des dépendances est porteur.** `@api.depends('current_demo_id.date_start')`
fait échouer la suite : pour savoir quels dossiers recalculer quand une
démonstration change, Odoo remonte la relation **en SQL**, ce qu'un Many2one
calculé non stocké ne permet pas — `ValueError: Cannot convert
commercial.deal.current_demo_id to SQL because it is not stored`, précédé d'une
vingtaine de `UserWarning` « should be searchable ». Les dépendances passent donc
par `demo_ids.<champ>`, un vrai One2many traversable. Ne pas « simplifier ».

**Import local obligatoire pour les constantes.** `res_partner` importe déjà
`CLOSED_STATES` depuis `commercial_deal` ; `DEMO_DEFAULT_DURATION` et `EMPTY_HTML`
sont donc importés **dans les méthodes**, pas en tête de fichier, sans quoi
l'import est circulaire.

### Deux chemins pour la même case, volontairement divergents

**Ceci décrit `19.0.6.0.0` ; `19.0.8.0.0` a coupé le lien — voir plus bas.** À
l'époque, `demo_requested` était `related` sur le partenaire : l'écrire depuis le
dossier écrivait la fiche client, qui planifiait aussitôt. Le dossier écrit donc
sous `with_context(jaltest_deal_demo_flow=True)`, et **`_schedule_requested_demo`
comme `_drop_untouched_requested_demo` sortent immédiatement sous ce drapeau**.
Le drapeau est **conservé** : il ne sert plus à empêcher une écriture croisée,
puisqu'il n'y en a plus, mais il documente et verrouille la séparation.

Garder les deux gardes et pas seulement la première n'est pas de la prudence :
sans la seconde, décocher depuis le dossier ferait tourner la suppression
conservatrice du partenaire *et* la suppression inconditionnelle du dossier, et
le résultat dépendrait de l'ordre d'exécution.

| | fiche client | dossier |
|---|---|---|
| cocher | crée tout de suite, valeurs par défaut | ne crée rien avant l'enregistrement, avec les valeurs saisies |
| décocher | supprime seulement une démo `auto_created` intacte | supprime la démonstration en cours, compte rendu compris |
| refus | aucun | `UserError` si résultat ou compte rendu non vide |

**C'est assumé.** Réconcilier les deux voudrait dire changer le comportement de
la fiche client, donc les 13 tests de `test_demo_validation.py` qui l'épinglent.
Avec le drapeau, ces 13 passent sans modification — c'est l'argument principal
du montage.

**`auto_created` reste `False`** sur les démonstrations créées depuis le dossier :
elles portent des valeurs saisies, et la fiche client ne doit pas pouvoir les
supprimer en silence. Conséquence directe : décocher **sur le partenaire** ne
touche pas une démonstration née du dossier.

### Le refus tient lieu de confirmation

Odoo ne sait pas poser une question au moment de l'enregistrement : `write()`
renvoie un booléen, seul un bouton peut renvoyer une action, et seul un bouton
porte `confirm=`. Une vraie confirmation à la sauvegarde demanderait du JS —
ce module n'embarque qu'un seul fichier d'assets, et le piège des assets rend
l'ajout coûteux.

D'où : enregistrer avec la case décochée alors que la démonstration porte un
résultat ou un compte rendu **lève un `UserError`** qui nomme ce qui serait
perdu et **renvoie vers l'Agenda**, où la démonstration se supprime et se
clôture depuis sa propre fiche. Quand résultat et compte rendu sont vides,
l'enregistrement supprime sans rien demander.

*(Le message a d'abord renvoyé vers un bouton « Supprimer la démonstration »
posé sur cet onglet ; ce bouton a été retiré ensuite, en même temps que
« Marquer comme réalisée » et le compte rendu, pour que la page planifie et que
l'Agenda exploite. Le contrôle, lui, n'a pas bougé : il lit `demo.notes` et
`demo.result` sur la démonstration, pas les champs du dossier, et fonctionne
donc alors même que le compte rendu n'est plus affiché ici.)*

**Le contrôle a lieu AVANT `super()`** : rien ne doit être écrit si l'on va
refuser. Et « vide » pour un champ Html vaut `<p><br></p>`, pas `''` — le refus
réutilise `EMPTY_HTML`, sans quoi vider le compte rendu dans l'éditeur refuserait
la suppression pour toujours.

### Ce que la page contient, et ce qu'elle laisse à l'Agenda

Interrupteur, *Personne rencontrée*, *Date et heure de début*, *Durée (heures)*,
puis le repliable. **Rien d'autre** : ni compte rendu, ni bouton. La page
**planifie**, l'Agenda **exploite** — on y clôture la démonstration, on y écrit
le compte rendu, on l'y supprime.

`demo_notes` reste un champ du modèle bien qu'il ne soit plus affiché : il ne
coûte rien (non stocké), l'inverse partagé fonctionne avec n'importe quel
sous-ensemble des cinq champs puisqu'il n'écrit que ce qui a changé, et le
supprimer imposerait de toucher le calcul, l'inverse et
`_create_demo_from_form` pour un gain nul. Conséquence directe : une
démonstration créée depuis cet onglet naît **toujours sans compte rendu**.

`current_demo_id` n'est plus chargé dans l'arche non plus — il ne l'était que
pour les `invisible=` des deux boutons.

### Ce que la page ne fait pas

**Le formulaire en ligne ne fait pas avancer l'état.** Le bouton d'en-tête
*Planifier une démonstration*, retiré ici, appelait `_advance_to('demo')` avant
d'ouvrir sa fenêtre ; créer une démonstration depuis l'onglet ne déplace donc
plus le dossier. `action_plan_demo` reste sur le modèle, sans bouton qui y mène.

**Après *Marquer comme réalisée*, la case reste cochée sans démonstration
derrière elle.** L'écran repropose des valeurs neuves, mais enregistrer ne crée
rien : la création suit une écriture *contenant* `demo_requested`. Pour la
suivante, décocher puis recocher.

### *Annuler* vit sur l'onglet Clôture, et ne peut pas disparaître

**C'est la seule façon d'annuler un dossier depuis l'interface**, et l'idée que
le kanban offrirait une colonne *Annulé* où glisser une carte est fausse sur ce
build : `state` ne porte pas `group_expand`, or une Selection ne reçoit
l'expansion par défaut que si `group_expand=True` est écrit sur le champ
(`fields_selection.py:88-90`), et `_read_group_fill_results` rend le résultat
brut sinon (`models.py:2321`). Mesuré : deux colonnes seulement (`contact`,
`demo`), aucune `cancel`, et zéro dossier annulé — donc pas même l'amorce d'une
colonne. `statusbar_visible` n'inclut pas `cancel` non plus.

Le bouton a donc été **déplacé**, `invisible=` inchangé, pas supprimé. Le retirer
pour de bon demande d'abord `group_expand=True` sur `state`, ce qui ramène aussi
les colonnes Prospect, Clôturé et Annulé.

### Le repliable, et le champ Html

Le bloc *Démonstrations précédentes* est un accordéon **Bootstrap écrit dans
l'arche**, vérifié à la main sur ce build : `collapse.js` est dans
`web.assets_backend`, `compileGenericNode` (`view_compiler.js:394-402`) recopie
tous les attributs sauf les quatre modificateurs, et le clic déplie réellement.
**Le déclencheur doit être un `<a>`, jamais un `<button>`** : le compilateur
traite `<button>` comme un bouton de vue (`view_compiler.js:311`) et lirait
`type="button"` comme un type d'action.

**`demo_notes` est le premier `fields.Html` du module**, sur un formulaire qui
porte `o_field_highlight`. La note *Field borders* ci-dessus disait « si l'un
devient `fields.Html`, revoir » : c'est fait, la règle
`html_editor.backend.scss:50-60` a désormais une cible ici. Vérifié à l'écran,
rien à corriger — mais le jour où le rendu du compte rendu changera, c'est là
qu'il faut regarder.

## L'interrupteur appartient au dossier (`19.0.8.0.0`)

**`commercial_deal.demo_requested` n'est plus un `related` vers le partenaire :
c'est un `fields.Boolean(default=False)` **stocké sur le dossier**.** La fiche
client garde le sien, inchangé ; les deux ne se parlent plus.

**Ce que le lien coûtait.** Deux dossiers du même client partageaient une seule
réponse, et la colonne *Démonstration* de la liste pouvait afficher « Oui » sans
qu'aucune démonstration existe sur ce dossier — elle lisait le drapeau du
partenaire. Elle lit maintenant l'interrupteur du dossier, et **ne bouge pas**
quand une démonstration est marquée réalisée ou annulée : c'est l'interrupteur
qui la commande, et il reste allumé.

**Aucun script de reprise, et c'est délibéré** : la base a été vidée le même jour
(voir *État de la base*). Sur une base qui aurait des données, la colonne
apparaîtrait vide partout — le `related` n'avait pas de colonne à reprendre.

### L'étape suit l'interrupteur, dans un seul sens

À l'enregistrement, quand le dossier crée réellement sa démonstration
(`_create_demo_from_form`), l'étape passe de **`contact` à `demo`**. Trois règles
qui vont ensemble :

- **depuis `contact` seulement.** Un dossier déjà au devis ou plus loin ne bouge
  pas ; il ne recule jamais.
- **décocher ne déplace rien.** La démonstration est supprimée, l'étape reste.
- **clôturer ou annuler une démonstration ne déplace rien non plus.** Le dossier
  reste à *Démonstration* jusqu'à ce que quelqu'un le déplace à la main.

Le déplacement passe par `write({'state': 'demo'})` et **non** par une
affectation : c'est `write` qui horodate `state_since`, exactement comme un
changement d'étape fait à la main. Le raccourci `_advance_to` n'a pas été employé
ici parce qu'il avancerait aussi un dossier en `prospect`, ce qui n'est pas voulu.

### *Passer au devis (sans démonstration)*

Bouton d'objet sur l'onglet *Démonstration*, dans le corps de la page —
l'en-tête reste sans bouton manuel. Visible seulement si
`invisible="demo_requested or state != 'contact'"`, c'est-à-dire interrupteur
éteint **et** dossier à l'étape Contact. Il appelle
`action_skip_demo_to_quotation`, qui répète les deux contrôles (un appel RPC ne
passe pas par l'arche) puis `_advance_to('quotation')` — lequel horodate et n'a
jamais fait reculer un dossier.

### Le document de demande de compte (`19.0.7.0.0`)

L'onglet *Information client* porte un groupe *Demande de création de compte
client* entre *Besoins Jaltest* et *Équipement* :
`account_request_file` (`fields.Binary`, **`attachment=True`**) et
`account_request_filename`. Le widget binaire standard rend déjà téléverser,
télécharger et effacer — pas de bouton manuel.

`attachment=True` veut dire que les octets partent dans `ir.attachment` : **une
seule colonne est créée**, celle du nom de fichier, vérifié contre
`information_schema`. `test_deal_form.py` épingle désormais l'ordre des groupes de
cet onglet et la liaison `filename=`.

## Le catalogue produit (`19.0.10.0.0`)

`jaltest.product` : `name`, `default_code` (unique), `description`, `sequence`,
`active`. Menu **Produits**, `sequence 22`, entre Contacts et Pipeline. Vue par
défaut **kanban**, liste et formulaire au sélecteur de vues.

**Pourquoi pas `product.template`.** Deux raisons, et la première est dirimante :
il aurait fallu `product` dans `depends`. La seconde est que les enregistrements
auraient été **partagés avec l'app Ventes** — renommer un article là-bas renomme
l'entrée du catalogue ici, et le supprimer force à choisir entre refuser la
suppression depuis une app tierce (`ondelete='restrict'`), détacher les lignes
d'équipement en silence (`set null`), ou les supprimer avec (`cascade`). Aucune de
ces trois réponses n'est acceptable. Le `product.template` nommé « jl », sans
référence, déjà présent dans la base de développement, montre ce qui entre par
cette porte.

**Aucun champ prix, donc rien à masquer.** Un champ qu'il faut penser à retirer de
chaque vue finit par apparaître dans celle qu'on a oubliée. Les vues du catalogue
sont **les siennes** — jamais une extension héritée des vues Ventes, sans quoi
retirer une colonne ici toucherait là-bas.

**Semé par fichier de données, avec `noupdate="1"`.** Les quatre articles JAL-
arrivent au `-u` sans ressaisie, et une correction faite à l'écran survit à la mise
à jour suivante. Corollaire à connaître : **corriger le XML n'atteint plus une base
où le module est installé** — il faut corriger à l'écran, ou écrire une migration.

**Retrait par `active`, jamais par suppression** — même motif que `jaltest.interest` :
un `unlink` retirerait le produit des lignes d'équipement qui le portent. Un produit
qui cesse d'être vendu doit rester lisible sur le matériel déjà posé.
`equipment.product_id` est en `ondelete='set null'` comme filet : si une suppression
a tout de même lieu, la ligne survit avec sa référence saisie.

**ACL `1,0,0,0` pour le commercial**, `1,1,1,1` pour le responsable — le même écart
que `jaltest.interest` : un catalogue partagé ne se renomme pas depuis un import.

### La référence de l'équipement : onchange, surtout pas `related`

`equipment.product_ref` reste un `fields.Char` saisissable, rempli par un
`@api.onchange('product_id')` **et seulement s'il est vide**.

**Pourquoi pas `related`, même stocké avec `readonly=False`** — c'est le piège :
un champ `related` est un champ **calculé** (`orm/fields.py:632`,
`self.compute = self._compute_related`) dont la dépendance est le chemin lui-même
(`:579`, `return [self.related]`). Stocké, l'ORM le recalcule donc à chaque
changement de `product_id` et **écrase en silence ce que le commercial a tapé**.

Et il tape vraiment : les licences et les câbles portent la référence du catalogue,
mais **l'interface Jaltest a une référence propre à chaque exemplaire**. Le test
`if not equipment.product_ref` est tout l'intérêt du montage — sans lui, toucher un
autre champ de la ligne rejouerait l'onchange et effacerait la saisie.
`expiry_date` et `serial_number` ne sont jamais touchés : ils décrivent l'exemplaire,
pas le produit.

**Un onchange se teste avec `Form`, pas avec `create()`.** `product_ref` est
`required=True` : `create({'product_ref': False})` viole la contrainte NOT NULL. Or
c'est justement à l'écran, avant enregistrement, que le champ est vide et que la
proposition doit se faire. `odoo.tests.Form` rejoue les onchanges comme le client.

### Une table, trois écrans, une seule arche

L'équipement s'affiche sur le dossier, sur la fiche client et en vue autonome. Les
deux premiers déclaraient chacun leur `<list>` **en ligne**, et une sous-vue écrite
dans une arche **remplace** celle du comodèle. Résultat : les mêmes colonnes
écrites trois fois, et la colonne *Produit* ajoutée une seule fois n'atteignait
qu'un écran sur trois.

Les deux `<list>` en ligne ont été supprimés : les trois écrans rendent
`view_jaltest_equipment_list`. **Le `context` reste sur chaque champ** — il est
propre à l'écran (`default_partner_id: partner_id` sur le dossier, `id` sur la
fiche) et la vue partagée ne peut pas le porter.

Deux détails à ne pas relire de travers : `get_view` **injecte** la vue du comodèle
dans l'arche renvoyée, donc un `<list>` reste visible sous le champ — ce n'est pas
un reste d'arche en ligne, la preuve est dans les colonnes. Et la largeur ne vient
pas du `<group>`, qui occupe déjà toute la feuille : c'est la **grille à deux
colonnes interne** au groupe qui coupe la table en deux, d'où `colspan="2"` sur le
champ, l'idiome déjà employé pour `jaltest_needs`.

## Le formulaire du dossier n'a plus d'onglets (`19.0.9.0.0`)

Le `<notebook>` a disparu. Six `<div>` nommés le remplacent, dans le même ordre,
chacun visible à sa seule étape :

| section | `invisible=` |
|---|---|
| `deal_jaltest` | `state not in ('contact', 'prospect', 'cancel')` |
| `deal_demo` | `state != 'demo'` |
| `deal_quotation` | `state != 'quotation'` |
| `deal_signed_quotation` | `state != 'signed'` |
| `deal_invoice` | `state != 'invoiced'` |
| `deal_closing` | `state != 'done'` |

**`deal_jaltest` couvre aussi `prospect` et `cancel`, volontairement.** La règle
stricte laisserait un dossier remis en brouillon — ce que fait *Remettre en
brouillon*, qui écrit `prospect` — ou annulé sans **aucune** section : un
formulaire vide sous l'en-tête.

**`Annuler` est SORTI de `deal_closing`, et il le fallait.** Le bouton se cache à
`done` et à `cancel` ; la section ne s'affiche qu'à `done`. Dedans, il aurait été
visible uniquement à l'état où il se cache — donc jamais. Et c'est **la seule façon
d'annuler un dossier depuis l'interface** (voir la note sur `group_expand`
ci-dessous : sans dossier déjà annulé, le kanban n'offre aucune colonne *Annulé* où
glisser une carte, et `statusbar_visible` n'inclut pas `cancel`).

`test_deal_form.py` a été réécrit, pas affaibli : il vérifie l'absence de
`<notebook>`, les six sections dans l'ordre, **chaque expression `invisible=` mot
pour mot**, l'existence réelle des clés citées sur la Selection, et que le bouton
*Annuler* n'est pas enfermé dans `deal_closing`. Piège rencontré : `//sheet/div[@name]`
ramasse aussi `oe_button_box` — la définition d'une section, c'est un div **nommé
ET porteur d'une condition**.

## Colonnes fixes au kanban (`group_expand`)

`KANBAN_STAGE_COLUMNS = ('contact', 'demo', 'quotation', 'signed', 'invoiced', 'done')`,
servi par `_read_group_states`, posé en `group_expand=` sur `state`.

**Signature : `(self, values, domain)` — trois paramètres sur ce build**, et non les
quatre `(values, domain, order)` des versions plus anciennes. Les deux chemins
d'appel concordent : `orm/models.py:2347` appelle `group_expand(self, values, domain)`,
et `web/models/models.py:942` appelle `field.determine_group_expand(self, values,
domain)`, qui relaie par `orm/fields.py:1930-1932`.

**`prospect` et `cancel` sont absents de la liste exprès, et gardent leur colonne
dès qu'un dossier s'y trouve.** Le cœur fait l'union : `orm/models.py:2374-2376`
réinjecte les groupes réels que la méthode a omis, et `web/models/models.py:948-952`
construit `dict.fromkeys(expand_values)` puis l'`update()` avec les groupes réels,
ce qui ajoute les clés manquantes. Vérifié avant d'écrire la méthode.

**Sans `group_expand`, aucune colonne vide n'existe** — c'est ce qui rendait
impossible le glisser-déposer vers *Annulé* : `fields_selection.py:88-90` ne donne
l'expansion par défaut à une Selection que si `group_expand=True` est écrit sur le
champ, et `models.py:2321` rend le résultat brut sinon.

**Ce changement n'a AUCUN test, et une version naïve passerait sans rien prouver.**
Côté client web, l'expansion n'a lieu que si le contexte porte `read_group_expand`
(`web/models/models.py:908-918`) — c'est le client qui le pose
(`relational_model.js:860`). Un `web_read_group` appelé sans ce contexte ne développe
rien : le test verrait deux colonnes et « réussirait » à prouver le contraire de ce
qu'il croit vérifier.

## Équipement (`19.0.4.0.0`)

`jaltest.equipment` : `partner_id` (cascade), `product_id` (→ `jaltest.product`,
`set null`, ajouté en `19.0.10.0.0`), `product_ref`, `product_name`, `expiry_date`,
`serial_number`, trié `expiry_date, id` (Postgres range les NULL en dernier, donc un
matériel sans date arrive après).

**Porté par le partenaire, pas par le dossier.** Une date d'expiration décrit la licence
d'un client, pas une ligne de devis. Sur le dossier il serait dupliqué entre les affaires
du même client, et un renouvellement — qui crée un nouveau dossier — le détacherait de
l'ancien.

**`product_ref` est du texte libre — et le raisonnement a évolué en `19.0.10.0.0`,
sans que l'invariant bouge.** La version d'origine disait : « un lien vers
`product.product` exigerait `product` dans `depends`, ce que le module s'interdit ».
C'était vrai, et **ça l'est toujours** : `depends` reste `base`, `mail`, `calendar`,
`contacts`, et rien d'autre, jamais. Ce qui a changé, c'est la conclusion qu'on en
tire — au lieu de renoncer au catalogue, on a écrit le sien, `jaltest.product` (voir
plus bas). La ligne prédisait d'ailleurs sa propre suite : « si les références
s'avèrent être une liste fermée, le motif `jaltest.interest` est éprouvé et bon marché
à répéter ». C'est ce qui a été fait.

La référence, elle, **reste un `Char` saisissable**, et ce n'est pas un oubli : une
référence accompagnée d'un numéro de série décrit l'exemplaire posé chez le client, pas
une catégorie.

**ACL `1,1,1,1` pour `group_commercial_user`, contre `1,0,1,0` pour `jaltest.interest`.**
Écart assumé : un catalogue partagé ne doit pas être renommé depuis un import, alors
qu'une ligne d'équipement est la donnée propre du commercial, qu'il doit pouvoir corriger
et supprimer.

**`equipment_count` est stocké ; « expiré » ne l'est pas.** Le compte ne dépend d'aucune
date, donc il se trie, se filtre et se regroupe sans risque. Un booléen « expiré » stocké
serait juste le jour de son écriture et faux le lendemain, en silence — d'où trois
filtres de recherche qui traversent la relation (`equipment_ids.expiry_date`) et **aucun
group_by sur l'expiration**. Regrouper sur `equipment_count` reste possible.

La colonne affiche **`0`** quand il n'y a rien : un blanc se lirait mieux mais imposerait
un second champ d'affichage, et un seul champ stocké sert à la fois la colonne et les
filtres.

### `commercial.deal.contact_full_name` — copié, pas relié

`compute + store=True + readonly=False + precompute=True`, avec un compute qui **ne
remplit que si le champ est vide**. Les trois mécanismes possibles ne sont pas
équivalents :

- `related` refléterait toujours la fiche et **écrirait en retour dessus** : aucune
  correction propre au dossier ne tiendrait.
- un `@api.onchange` ne se déclenche que dans un formulaire ouvert, or **les dossiers
  naissent de la conversion en un clic**, sans formulaire — tous seraient vides.
- le compute stocké remplit à la création et laisse ensuite la valeur tranquille.

Changer de partenaire vide le champ dans `_onchange_partner_id` pour que la nouvelle
valeur puisse s'installer — le seul cas où écraser est juste.

**La liste des contacts reste sur `commercial.deal`**, et ses colonnes décrivent le
client : un client à plusieurs dossiers y apparaît donc plusieurs fois, avec les mêmes
valeurs. Choix assumé — cette liste est la route directe vers le formulaire à six
onglets, l'écran de travail quotidien. Aujourd'hui la quasi-totalité des clients n'a
qu'un dossier. Si le rapport change, déplacer la liste sur `res.partner` est un
changement de vue, pas de données.

## Known-redundant code, kept on purpose

- **Three `commercial.deal` methods no longer have a button, and they are one
  decision, not three.** `action_plan_demo`, `action_mark_demo_done` and
  `action_delete_current_demo` were all reachable from the deal form until
  `19.0.6.0.0` moved planning inline and handed completion, deletion and the report
  to the Agenda. Each is still callable by RPC, each still carries its own guard and
  error message, and `action_mark_demo_done` is a *relay* to
  `commercial.demo.action_done` — deleting it would not delete a second path to
  `done`, because there never was one. They are kept together so that a future
  session either restores buttons for all three or removes all three; picking them
  off one at a time is how the set drifts. **`test_view_buttons.py` no longer covers
  any of them** — it walks buttons that exist in views, so an unreferenced method is
  invisible to it. That is the real cost of keeping them.

- **`commercial_deal.copy_data` (`commercial_deal.py:195-200`) is redundant with
  `create`, not load-bearing.** It sets `name` to `_("Nouveau")` on a copy — but `name`
  is `copy=False` (`:22`), so `super().copy_data()` already omits it, and the `create`
  override (`:186-193`) fires on **both** `not vals.get('name')` *and*
  `vals['name'] == _("Nouveau")`. Traced through `copy()`, `copy({'name': 'X'})` and
  with the override deleted: the sequence number that comes out is identical in all
  three. Removing it changes no behaviour. It is scheduled for removal, deliberately not
  bundled with the `create="0"` change. Until then, do not "fix" `create` on the
  assumption that `copy_data` guarantees the `"Nouveau"` sentinel — the two are a
  duplicated rule that can drift, which is the actual reason to delete it. Note the UI
  route is already gone: `create="0"` on the deal views also disables Duplicate
  (`views/utils.js:164-165`), so `copy()` is now reachable only from Python and RPC.

## Tooling gotchas on this machine

- **Excel libraries are already present** in the bundled Python of the build you are on,
  `…\<build>\python` — the version list was taken on the home PC (**openpyxl 3.1.2**
  read + write `.xlsx`, **xlsxwriter 3.1.9**, xlrd 2.0.1 legacy `.xls` read only;
  `odfpy` and `pandas` **not** available). On the office PC only `openpyxl` has been
  confirmed present, by `tests/test_salesperson_workflow.py`, which builds a real `.xlsx`
  and would skip if the import failed.
- **Run `--test-tags` from PowerShell, not Git Bash.** Bash rewrites the leading slash of
  `/commercial_jaltest` into a Windows path; Odoo logs
  `Invalid tag C:/Program Files/Git/commercial_jaltest`, runs **0 tests**, and still
  reports `0 failed, 0 error(s)` — a green run that tested nothing.
- **Piping into `odoo-bin shell`:** use Bash `< script.py` redirection. PowerShell's `|`
  prepends a UTF-8 BOM and Python dies with
  `SyntaxError: invalid non-printable character U+FEFF`.
- **stdin is decoded with the console codepage**, so accented literals in a piped script
  arrive corrupted. Write verification scripts in `\uXXXX` escapes or keep them ASCII —
  this once made six correct country lookups look like failures.
- **Browser tests are skipped** here: Odoo drives Chrome over the DevTools websocket and
  `websocket-client` is not installed (Chrome itself is). Do not report a skipped
  browser test as a pass.
- **A running server does not pick up changed Python.** `-u` in a separate process
  updates the database — views, menus, versions all refresh — but the long-running
  server keeps the old module in memory. Odoo's registry reload re-instantiates model
  classes from whatever is already in `sys.modules`; it never re-executes a changed
  `.py`. The symptom is brutal to diagnose: **new buttons appear and clicking them says
  the method does not exist**. After any Python change, restart the serving process, and
  check its start time is later than the file's mtime before believing a browser test.
- **`PermissionError: [WinError 5]` from `_file_gc` during a test run is not a failure.**
  Core's opportunistic filestore collector (`ir_attachment._gc_file_store_unsafe`, called
  `os.unlink`) hits a Windows file lock and logs a full traceback at **INFO**, followed by
  `filestore gc N checked, 0 removed`. It is core's, not ours, it does not touch the test
  result, and the run still ends `0 failed, 0 error(s)`. A traceback in the log is not the
  same thing as a failing test — read the summary line, not the scariest line.
- **Odoo logs in UTC, Windows reports local time.** A one-hour gap between an Odoo log
  line and a `CreationDate` / `LastWriteTime` is that offset, not a real ordering. Align
  them before drawing conclusions about what happened first — this nearly sent the
  "stale process" diagnosis the wrong way.
- **A test can pass for weeks on the development database and be broken.**
  `test_salesperson_cannot_touch_a_partner_outside_the_pipeline` created its partner
  with `supplier_rank=1` — a field from the **`product`** module, which is not in this
  module's `depends`. It passed because `product`, `sale` and `sale_management` happen
  to be installed on `commercial_jaltest_db`. On a clean install of this module alone
  it raised `ValueError: Invalid field 'supplier_rank' in 'res.partner'` and errored
  before its first assertion. **Running the suite with `-i` against a throwaway
  database is the only way this class of accidental dependency shows up** — `-u` on the
  working database never will, because the extra modules are already there. Create one
  (`commercial_jaltest_test` exists for this) rather than trusting a green run on a
  database that carries other apps.
- **A button whose method is missing is invisible until clicked.** The view loads fine
  and the error only reaches the user at click time, so eyeballing the XML proves
  nothing. `tests/test_view_buttons.py` walks every view in the module and asserts each
  `type="object"` button resolves on its model — sub-views included. Keep it green.

## The import, and the Pipeline — both settled on 3 August 2026

Written at the end of the session of 3 August 2026 and **rewritten the same morning on
the office PC**, where both items were carried out. What follows is measurement, not
plan.

### 1. The 55-row import is DONE — verify before redoing it

The user believed at the close of the session that it was still outstanding, "three
sessions running". **It is not.** Measured minutes before this was written:

```
Prospects  Jaltest (1) (1).xlsx — 2026-08-03 01:24:02    548 fiches
prospects_exemple.xlsx — 2026-07-30 15:29:54               3
liens jaltest_interest                                   624
AUTO DIAG SERVICE 77 / TANGER SERVICES LOGISTIQUES /
Chantier Naval Marine Technologie / Student              PRESENT
```

Those four names are the tell: they exist **only** because of the *Nom complet* fallback
(`36700c7`), so their presence proves the 55 rows went in. 548 rows in one batch, not 493.

**But re-check the batch timestamp before concluding anything.** It has moved four times
now — `21:20` → `23:30` → `00:24` → `01:24` → `08:29` (3 Aug, office PC, 547 rows under
the label `Prospects  Jaltest (1) (1) (1).xlsx`) — because the prospects are deleted and
re-imported outside these sessions. At the 08:29 re-import the `prospects_exemple.xlsx`
batch and its 3 rows disappeared entirely. The count and the four names are the reliable
test, not the timestamp, and not memory of a previous session.

Re-running the import when it is already done is harmless (all rows match on email and
are skipped as duplicates, `0 créés`), so the cost of checking is far below the cost of
assuming either way.

### 2. The Pipeline kanban — built in `19.0.5.0.0`

**Access.** Menu *Pipeline*, `sequence 25`, on `action_commercial_deal_pipeline`
(`commercial.deal`, `view_mode="kanban,list,form"`, same search view). Its context
carries only `default_user_id`: **no filter is applied by default** since
`19.0.13.0.0`. The Pipeline therefore opens on every deal, closed and cancelled
included. The *En cours* filter (`filter_open`, at the search view) still exists and is
applied by hand from the dropdown by anyone who wants those three columns hidden.

**There is one kanban arch, `view_commercial_deal_kanban`, and both actions resolve to
it** by model + view type — neither names it in `view_ids`. The Contacts action already
had `list,kanban,form` before this change, so the kanban was always one click from the
list; Pipeline only changes which view opens first. **Editing the
card edits it for both menus, deliberately.** `create="0"` lives on the arch, so it holds
from either entry point.

**The card — four rows, and no more.** The user's rule: *"four things I read instantly
rather than ten I scan."*

| row | field | answers |
|---|---|---|
| 1 | `partner_id`, bold | who |
| 2 | `jaltest_interest_ids`, `many2many_tags` | what they want |
| 3 | `days_in_state`, coloured | how stuck |
| footer | `user_id` avatar + `activity_ids` `kanban_activity` | whose, and what's next |

**Removed from the card:** `name` (the `DEAL/2026/01903` reference — already in the list
and on the form) and `signature_date` (visible only in one column, which already says the
deal is signed).

**Thresholds: muted < 15 days, warning 15–30, danger > 30**, written as nested ternaries
in `t-attf-class` — the shape core uses (`project_project_views.xml:462`). To be revisited
once real movement is visible.

**An `<i class="fa …"/>` needs a `title`.** `ir_ui_view` logs *"A `<i>` with fa class must
have title in its tag, parents, descendants or have text"* and prints a *View error
context* block — at **WARNING**, so the module still loads and the tests still pass. It is
easy to miss; the existing `fa-pencil` on this card already had one.

### `state_since`, and the two silent failures avoided

Nothing on the model answered "how long has this sat here": `write_date` means *last
touched by anything*, and `activity_state` only works if activities are actually
scheduled.

```
state_since = fields.Datetime("Dans cette étape depuis", readonly=True, copy=False)
```

Stored, and safe to store — it records **an event**, not a judgement about today, so
unlike a stored "expired" boolean it can never go stale. `days_in_state` is a
**non-stored** Integer computed from it, for the card and its colour only. The stuck
filters need no computed field at all: they compare `state_since` to a relative date in
the domain, the same technique as the equipment expiry filters. (`days_in_state` *cannot*
serve them — not stored, therefore not searchable.)

**Two things the agreed plan got wrong, both of which fail quietly. This is the part
worth keeping.**

**1. A `pre-` migration was impossible, not merely suboptimal.** The plan called for a
`pre-` script backfilling `state_since = write_date`. A `pre-` script runs *before* the
registry update — before the column it writes to exists — so the `UPDATE` raises
`UndefinedColumn` and the upgrade dies. The pre/post split is not a matter of taste: use
`pre-` only to **rescue** something the registry update is about to destroy (as
`19.0.3.0.0` does), and `post-` to **fill or align** something the registry update has
just created. Nothing is dropped here, so there is no race to avoid — the same reasoning
already recorded for `19.0.2.13.0/post-migrate-license-types.py`.

**2. A `default=` on the field would have voided the backfill in total silence.**
`_init_column` (`orm/models.py:3137-3160`, read on `20260702`) runs
`UPDATE … SET col = <default> WHERE col IS NULL` over existing rows **during the registry
update**, i.e. before any `post-` script. So `default=fields.Datetime.now` would have
dated every pre-existing deal to the moment of the upgrade, and the script's
`WHERE state_since IS NULL` would then have matched **zero rows** — no error, no warning,
an empty log line, and 13 deals displaying a confident, wrong *"0 j."*. The field
therefore carries **no default**, and `create()` stamps instead (`vals.setdefault`, so an
explicit value from a test or a data load survives).

Generalise both: **a migration guarded by `IS NULL` is only correct on a field with no
default**, and the guard is what protects rows created *after* the upgrade from being
aged by their `write_date`. Drop the guard and you trade one silent failure for another.

**The `write` override partitions the recordset**, and that is not an optimisation.
`vals` is shared across the whole recordset, so stamping without sorting would reset the
clock on deals *already* in the state being written — a bulk write, or a drag released
back into its own column, would erase the very ageing the card exists to show. An explicit
`state_since` in `vals` passes through untouched, for the same reason as the `setdefault`.

Migration `19.0.5.0.0/post-migrate-state-since.py` backfills from `write_date` and **says
in the log that the value is an approximation** — `write_date` is the last write of any
kind, not the last state change. Measured on the real database: **13 deals stamped, all
from today**, because the morning's re-import and conversions had touched every one. The
whole board therefore reads *0 j.* right now; the approximation is at its worst on day
one and each deal becomes exact at its next state change.

**Backward drags stay permissive — decided by the user.** Correcting a mis-click by
dragging back is wanted behaviour, and the documentary constraints hold either way. Do
not "fix" this with a `write` override; `test_drag_backwards_is_allowed` pins it.

### What a drag actually does — verified in the Odoo source, do not re-derive

`dynamic_group_list.js:143-144`: a kanban drag is
`record.update({ [groupByField]: value }, { save: true })` — a **plain write on the
groupby field**. Consequences, all confirmed by reading:

- **`_advance_to` is bypassed.** Its two guards live inside the method, so a drag can move
  a deal *backwards* and can pull one out of `cancel` without the "remettez-le en
  brouillon" error.
- **The `@api.constrains` still fire.** `_check_required_documents` and
  `_check_single_open_deal` are declared on `state`, so dragging to *Bon de commande* without
  the signed PDF, or to *Clôturé* without the invoice PDF, raises and the card **snaps
  back** — `dynamic_group_list.js:148-151` reverts on exception. This is *enforced twice,
  on purpose* paying off.
- **Dragging to Démonstration does NOT tick `demo_requested` and creates no Agenda
  entry.** The drag writes `state` only; the scheduling hangs off `demo_requested` on
  `res.partner`. Three distinct paths exist and they do different things:

  | path | advances state | creates the demo | Agenda entry |
  |---|---|---|---|
  | drag to Démonstration | yes | no | no |
  | button *Planifier une démonstration* (`action_plan_demo`) | yes | opens a prefilled form | on save |
  | the inline form on the Démonstration tab, **since `19.0.8.0.0`** | **yes, `contact` → `demo`** | yes, on save | on save |
  | ticking *Démonstration demandée* on the **partner** form | no | yes, automatically | yes |

  The third row changed in `19.0.8.0.0`: the inline form used to leave the state
  alone, and now moves it — from `contact` only, never backwards. The fourth row is
  the **partner** path, which is the only one `demo_requested` on `res.partner` still
  drives; the deal has its own switch.

  **Leave it that way.** Making a drag tick `demo_requested` would let an accidental drag
  silently book a calendar slot — the same instant side effect already rejected on the
  `boolean_toggle` (`243a0a4`).

**`tests/test_state_since.py` covers all of it** — 12 tests: the stamp on `create`, on a
state change, and *not* on an unrelated write, a same-state write, or the untouched half
of a mixed recordset; `days_in_state` arithmetic, its zero-without-a-stamp reading and its
non-storage; both stuck filters, read **out of the search view's arch** and evaluated with
`safe_eval` under `context_today` / `relativedelta` — so a typo in the domain fails the
test rather than the screen; and the two drag equivalents, `write({'state': 'signed'})`
refused without the PDF, `write` backwards allowed.

## Current state

### État de la base au 5 août 2026 — vidée exprès, pas perdue

**La base de développement `commercial_jaltest_db` a été vidée de ses données
métier le 5 août 2026, volontairement, par l'utilisateur depuis le navigateur.**
Ce n'est pas un incident : les ~547 prospects importés, les 12 dossiers et les
démonstrations ont été supprimés pour repartir propre. Ne cherchez pas à les
restaurer et ne concluez pas à une corruption.

| | avant | après |
|---|---|---|
| `commercial.deal` | 13 | **0** |
| `commercial.demo` | 8 | **0** |
| `res.partner` visibles | ~550 | **3** |

Restent en base, **archivés et non supprimés**, trois partenaires qu'une donnée
d'un autre module retenait : *Garage Bennani SARL* (facture `INV/2026/00001`
postée), *Agri Services Dubois* et *ahmed garage* (bons de commande `sale.order`).
`account/models/partner.py:792-804` refuse la suppression d'un partenaire porté
par un `account.move` en `draft` ou `posted`, et `sale_order.partner_id` est en
`ondelete=restrict`. Les archiver était la sortie propre — la comptabilité et les
ventes n'ont pas été touchées.

**Conséquence pour qui reprend le travail : l'écran est vide, et c'est normal.**
Il faut réimporter un fichier de prospects pour retrouver de quoi cliquer. Les
tests, eux, créent leurs propres données et ne dépendent d'aucune de celles-ci.

### Tests

**120 tests, 119 green, 1 skipped**, measured on **`commercial_jaltest_test`** —
a throwaway database built with `-i`, not the working one. **Run it there, not on
`commercial_jaltest_db`**: the working database carries Sales and other apps, which
is exactly how a test came to depend on `supplier_rank` for weeks without anyone
noticing (see *Tooling gotchas*).

It was **109 tests** after the
deal took over its own switch (`19.0.8.0.0`), **99 tests** after the inline
demonstration (`19.0.6.0.0`) and **73 tests, 72 green, 1 skipped**, measured on the
**office PC (`20260702`) on 3 August 2026** — 61 before the Pipeline work, 12 added with
it. The earlier "31 on the office PC" figure was stale and has been removed: the suite
runs identically on both builds, and the only skip on either is
`test_pdf_viewer_renders_in_browser`. The ten added since the rework are the ones that would have
caught the bugs found afterwards: the returned action being renderable, the deal views
refusing creation, the salesperson walking the workflow on their own rights, the two
conversion-isolation tests, and four covering the import of `contact_full_name`.

**The import reads the labels the screen displays.** The Prospects list relabels its
columns with `string=` on the arch, and `HEADER_ALIASES` did not know those labels: a
file built by recopying the screen died on *« Aucune colonne Nom n'a été trouvée »*,
because `Entreprise` mapped to nothing, and `Intérêts` was silently dropped into
"Colonnes ignorées" so the licence type was never written. `entreprise`, `interets` and
`interet` are now aliases; every older spelling was kept, so existing spreadsheets still
import. `TEMPLATE_HEADERS` and the wizard's help box now carry the same eight labels, in
the list's order, with `Type / Réseau social` last — still imported, still regroupable,
just no longer a column on screen.

**`TestTemplateMatchesAliases` makes the mismatch structurally impossible.** Nothing in
the code linked the downloadable model to the header reader, so renaming one without the
other produced a file *we* supply that *our own* import rejects. Two tests now assert
every `TEMPLATE_HEADERS` entry resolves through `HEADER_ALIASES`, and that no two of them
claim the same field — the second matters because `_map_headers` is first-wins, so a
duplicate would land a column the user filled in "Colonnes ignorées". Verified by
breaking a header on purpose and watching it fail before restoring.

Open, and deliberately carried forward:

- **The PDF viewer has never been confirmed on screen by a test.** The widget is
  registered, the iframe points at `/web/content`, PDF.js is on disk and the stored bytes
  begin `%PDF-` — but the browser test is skipped for want of `websocket-client`, which
  was declined. Status: **verified by hand, not by test.**
- **`C:\OdooProjects\jaltest_install.conf` is stale** — it points at the old **20260702**
  build and `db_name = odoo19`, a database that no longer exists. It belongs to the
  *other* project (`jaltest_service`, on database `odoo`). Left alone on purpose; a job
  for another day.

See `HANDOVER.md` for the model inventory, the measured end-to-end results and the
production deployment steps.
