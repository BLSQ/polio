# POLIO-2239 — Remaining work on the backend branch

Branch: `chore/POLIO-2239-add-vaccine-combinations-to-campaign-creation` (polio plugin repo, `plugins/polio`).

## Context

- **Feature**: adds 8 vaccine values (`IPV`, `fIPV`, `IPV & bOPV`, `fIPV & bOPV`, `IPV & nOPV2`, `fIPV & nOPV2`,
  `IPV & nOPV2 & bOPV`, `fIPV & nOPV2 & bOPV`). It also restricts which vaccines a campaign's virus allows. Spec matrix:

  | cVDPV1 (`PV1`) | cVDPV3 (`PV3`) | cVDPV2 | WPV1 | PV1 & cVDPV2 / cVDPV1 & cVDPV2 |
  |---|---|---|---|---|
  | bOPV, IPV, fIPV, IPV+bOPV, fIPV+bOPV | same as cVDPV1 | nOPV2, IPV, fIPV, IPV+nOPV2, fIPV+nOPV2 | same as cVDPV1 | everything except mOPV2 (11 values) |

- **Domain rule**: fIPV has no stock of its own and draws on the IPV stock. Stocks (`VaccineStock`) and VRFs
  (`VaccineRequestForm`) only ever hold *individual* vaccines that have their own stock (`mOPV2`, `nOPV2`, `bOPV`,
  `IPV`). Scopes can hold combinations and fIPV.
- **Stored values**: vaccine values are stored as plain strings in `CharField`s with choices. Combinations use `" & "`
  as the separator. **This doesn't change**: the database and API keep the same strings.
- **Scope of this PR**:
  1. move *all* vaccine and virus logic of the polio plugin into one package, `plugins/polio/vaccines/` (3d), built on
     frozen dataclasses (`Vaccine`, `Virus`) that carry their own domain attributes, with module-level constants
     (item 3);
  2. add the missing vaccine values and per-virus rules;
  3. handle the conversion between what a scope holds and what stock and supply-chain code needs (fIPV→IPV, splitting
     combinations) in that module only.
- **Frontend**: a separate, already-approved frontend PR will be merged *into this branch*. This branch only has to make
  the backend ready for it.
- **Merging**: PRs are squash-merged, so commit history on the branch doesn't matter.

### Relevant test modules

All under `plugins/polio/tests/`:

- `test_vaccine_stock_archive_task`
- `test_add_stock_history_command`
- `models.test_campaign_models`
- `models.test_round_models`
- `models.test_vaccine_stock_models`
- `api.campaigns.create.test_create_campaign`
- `api.campaigns.update.test_campaign_update`
- `api.campaigns.dropdown.test_serializers`
- `test_subactivities`
- `test_supply_chain_dashboards`
- `test_vaccine_repository_forms`
- `test_vaccine_repository_reports`

### Working method

- When fixing a bug, first write or adjust a test that fails because of it, then fix the code. Item 1 was done that way.
- Suggested order:
  1. 3a–3c: the dataclasses, with their tests (done)
  2. 3d: split into the `vaccines` package, tests moved to `tests/vaccines/` (done)
  3. 3e: strict parsing — Part A, decisions D1–D3 and B1–B4 done; rest of Part B place by place (**next: B5**), then Part C
  4. 3f: rename the choice lists, switch the model fields, update the tests
  5. 3g: literal strings → constants
  6. 4: serializers (4b also removes `VACCINES_BY_VIRUS` and `invalid_vaccines_for_virus`)
  7. 6: leftovers

---

## Business logic changes in this PR

Every behaviour change compared with `develop`, found by reading the full diff (not just the intended feature). Each one
must be classified as **intended and tested** or **bug to fix** (item 2).

- **Initial assessment** is a reviewer's first read, not a decision.
- **"Existing data"** means the change also affects campaigns, stocks or configs that exist today, not only the new
  vaccine values.
- **"Tests"** describes what the branch tests today.

### Campaign and scope rules

| ID | Change | Where | Before → After | Existing data? | Tests today | Initial assessment |
|---|---|---|---|---|---|---|
| BL-1 | 8 new scope vaccine values | `vaccines.py` (`VACCINES`), scope fields' choices, migration `0258` | Not accepted → accepted on campaign, round and sub-activity scopes | No | Yes | Intended (the feature) |
| BL-2 | Scope vaccines checked against the campaign virus on create/update | `api/campaigns/serializers/campaigns.py` `_validate_vaccines_against_virus` | No check → values not in `VACCINES_BY_VIRUS[virus]` are rejected (400). No restriction when the virus is empty, unknown or `PV2`. | Yes: new mOPV2 scopes are refused for every virus; `nOPV2 & bOPV` only for the two-virus combinations | Yes (create and update tests) | Intended, but confirm with product that mOPV2 is no longer selectable |
| BL-2a | Only *new* values are checked; "stored" means every scope of the whole campaign | same | n/a → an invalid value on one round can be added to any other round | Yes | Partly (`test_update_keeps_stored_vaccine_not_allowed_for_virus`) | Probably a bug: should be per object (item 4c) |
| BL-2b | Changing the virus doesn't re-check existing scopes | same | n/a → a campaign can end up with scopes its new virus doesn't allow | Yes | `test_update_validates_new_vaccine_against_the_submitted_virus` covers new values only | To decide: the frontend clears invalid vaccines on virus change (item 7b); should the backend enforce it too? |
| BL-3 | Same check on sub-activity scopes | `api/subactivities/serializers.py` `validate` | No check → rejected (400) | Yes, same as BL-2 | Yes | Intended |
| BL-3a | Sub-activity check looks the campaign up by `obr_name` across all accounts, deleted campaigns included | `_campaign_under_edit` | n/a → may validate against another account's campaign virus | Yes | No | Bug (item 4d) |
| BL-4 | `CountryPlan.vaccine` accepts the new values, including fIPV and combinations | `models/country_plan.py`, migration `0258` | 4 values → 12 values | No | No | To confirm: should a country plan hold fIPV or a combination, or only stock vaccines? |

### Stock and supply chain

| ID | Change | Where | Before → After | Existing data? | Tests today | Initial assessment |
|---|---|---|---|---|---|---|
| BL-5 | The stock calculator counts combined and fIPV scopes | `VaccineStockCalculator` eligible rounds (`models/base.py`) | A VRF only counted when a round had a scope with exactly the stock's vaccine → also counts when the scope is a combination containing it, or fIPV for IPV | **Yes**: VRFs of existing `nOPV2 & bOPV` campaigns now count for the nOPV2 and bOPV stocks, so live stock figures change | IPV/fIPV only (`test_ipv_stock_sees_*`); nothing with legacy `nOPV2 & bOPV` | To confirm with product. If intended, add a legacy-data test and decide what to do about history that's already archived (BL-6). |
| BL-6 | The archive task archives combined and fIPV scopes, and IPV | `tasks/archive_vaccine_stock_for_rounds.py` | Looped over every scope value; `nOPV2 & bOPV` had no stock, so nothing was archived for those rounds → loops over individual vaccines; combined scopes are archived for each component; IPV added | **Yes**: the next run creates nOPV2/bOPV history for existing `nOPV2 & bOPV` rounds. History already archived isn't recalculated (it was computed under the old rule, BL-5), so live and archived figures disagree. | IPV/fIPV tests + duplicate-round test; nothing with legacy `nOPV2 & bOPV` | To confirm; decide whether existing history needs a recompute |
| BL-6a | Archive task returned a round twice when several scopes matched | same | n/a | Yes | Yes | ✅ Bug, fixed (item 1) |
| BL-7 | `add_stock_history` command, same change as BL-6 | `management/commands/add_stock_history.py` | Same as BL-6 | Yes | Yes, including legacy `nOPV2 & bOPV` | To confirm together with BL-6 |
| BL-8 | Default doses-per-vial Config gets IPV = [1, 5] for every account | data migration `0259_add_ipv_doses_per_vial_config.py` | No IPV key → `[1, 5]` added to every `vaccine_doses_per_vial` Config that doesn't have it. Reverse is a no-op. | Yes (Configs of every account) | No | To confirm the values with product; align `DOSES_PER_VIAL` (item 3a) |
| BL-9 | Doses per vial with a missing Config key returns `None` instead of failing | `VaccineStockCalculator.get_doses_per_vial` | `content[vaccine]` → `KeyError`/500 → `.get()` → `None` | Yes (any stock whose vaccine is missing from the Config) | Yes (`test_missing_config_key_returns_none_instead_of_raising`) | Probably intended; check the callers and the frontend handle `None` |
| BL-10 | `VaccineStock.vaccine` choices narrowed to individual vaccines | `models/base.py`, migration `0258` | Any of the 4 old scope values, including `nOPV2 & bOPV` → only mOPV2/nOPV2/bOPV/IPV | No: production holds no `nOPV2 & bOPV` stock or VRF (checked, item 3e) | No | Intended |
| BL-11 | Supply chain dashboard: fIPV campaigns count as IPV for the next campaign start date | `api/dashboards/supply_chain.py` | fIPV campaigns never matched a stock → they match the IPV stock | No (fIPV is new) | Yes (`test_vrf_destruction_report_window_is_closed_by_*` in `test_supply_chain_dashboards.py`) | Intended |
| BL-12 | Round dropdown lists fIPV scopes as IPV, without duplicates | `api/campaigns/serializers/dropdown.py` `single_vaccines_of` | fIPV not possible → shown as IPV | No | Yes | Intended |

### Vaccine repository

| ID | Change | Where | Before → After | Existing data? | Tests today | Initial assessment |
|---|---|---|---|---|---|---|
| BL-13 | Forms repository: filtering by an individual vaccine also returns combined-scope rows (fIPV is filtered as IPV) | `api/vaccines/repository_forms.py` filter backend | `vaccine_name=nOPV2` matched only `nOPV2` rows → also `nOPV2 & bOPV` rows | **Yes** (legacy `nOPV2 & bOPV` rows) | IPV/fIPV only | To confirm; add a legacy-data test |
| BL-14 | Forms repository: a combined-scope row shows the VRFs, pre-alerts and Form A of each component | `get_vrf_data`, `get_pre_alerts_data`, `get_form_a_data` | Looked up `vaccine_type == <scope value>`, so nothing for combinations → documents of each stock vaccine. The same document can now appear on several rows of a round (e.g. an `IPV` row and an `IPV & bOPV` row). | **Yes** (legacy `nOPV2 & bOPV` rows now show documents) | Yes for IPV combinations | To confirm, including the repetition |
| BL-15 | Forms repository: combined-scope rows are listed when any component has a VRF or Form A | `has_vaccine_module_input` | Combined rows never matched, so they were hidden → listed | **Yes** (legacy `nOPV2 & bOPV` rows appear) | IPV only | To confirm; add a legacy-data test |
| BL-16 | Reports repository: filtering by a combined vaccine returns the reports of each component's stock; fIPV is filtered as IPV | `api/vaccines/repository_reports.py` | `vaccine=<value>`, so combinations matched nothing → `vaccine__in=<components>` | Yes (filtering by `nOPV2 & bOPV` now returns results) | Yes | Intended |

### Exports and unrelated changes

| ID | Change | Where | Before → After | Existing data? | Tests today | Initial assessment |
|---|---|---|---|---|---|---|
| BL-17 | Calendar Excel export: cells with an unknown vaccine value are coloured orange | `export_utils.polio_vaccines` | Unknown → no colour → `OTHER_VACCINE_COLOR` | **Yes**: rounds whose vaccine string isn't one of the 4 known keys, e.g. multi-scope rounds `"bOPV, nOPV2"`, are now orange | No | To confirm (item 6a); possibly only colour known `Vaccine` values |
| BL-18 | Reasons-for-delay list ordered by id | `api/rounds/reasons_for_delay/views.py` | Unordered → `order_by("id")` | Yes (API order) | Indirectly | Unrelated to the ticket (likely a test-flakiness fix). Fine to keep, but list it in the PR description. |

### Changes with no expected behaviour change (to verify)

| ID | Change | Where | Why no change is expected | To do |
|---|---|---|---|---|
| BL-19 | nOPV2 round checks use a list instead of a substring search | `api/campaigns/vaccine_authorizations/utils.py`, `api/campaigns/serializers/campaigns.py` ×2 | `"nOPV2" in "<joined string>"` matched the same values as list membership, for all existing values | ✅ Covered by `test_campaign_single_vaccines.py` (every nOPV2 combination, legacy one included, on create, update and across the country) |
| BL-20 | The `single_*` properties split every combination, not only `nOPV2 & bOPV` | All `single_*` properties (through `individual_vaccines` since 3e B1) | Same result for the 4 old values; only new values are affected (BL-1) | ✅ Covered by `IndividualVaccinesTestCase.test_legacy_values_are_unchanged` |
| BL-21 | `RoundQuerySet.filter_by_vaccine_name` matches combinations and removes duplicates; with 3e B4, a parameter that isn't exactly a stored value (reordered, unspaced or padded combination such as `nOPV2 & IPV`) matches nothing instead of being parsed leniently | `models/base.py` | No production caller, so no runtime effect | ✅ Covered by `RoundQuerySetVaccineFilterTestCase` (3e, B4) |
| BL-22 | **Proposed, not done.** `Campaign.virus` labels: `PV1` → "cVDPV1", `PV3` → "cVDPV3", to match the frontend (`js/src/constants/virus.ts`) | `Virus` constants (`label=`), plus an `AlterField` on `Campaign.virus` in migration `0258` | Today every label equals its value, as on `develop`. No code calls `get_virus_display`; labels only show in Django admin, DRF `OPTIONS` metadata and choice error messages | Decide whether to do it. If yes: change the two labels, fold the `AlterField` into `0258`, update `VirusValuesTestCase.test_the_choices`, list it in the PR description |
| BL-23 | **Decided (D1); ✅ done (3e B1–B3).** Stored scope values are parsed strictly | `single_*` properties (`models/base.py`), dashboard, dropdown (3e B1–B3) | An unknown stored value was split on `&` and shown as is → `ValueError` (500 on the campaign endpoints, and on saving any campaign of the same country) | No: production holds no unknown value (checked 2026-12-07) | Part A helpers; `test_an_unknown_stored_value_raises` in `SingleVaccinePropertiesTestCase`, the dropdown serializer tests and `test_supply_chain_dashboards.py` | Intended |
| BL-24 | **Decided (D2), not done.** Forms repository: an unknown `vaccine_name` filter returns nothing | `api/vaccines/repository_forms.py` filter backend (3e B9) | Exact match on the raw string → no result. Same results on production data, where no unknown value is stored | No | No | Intended; same as the reports repository and `filter_by_vaccine_name`. A 400 is preferred in the long run (item 9) |
| BL-25 | **Decided (D3), not done.** Archive task: the `vaccine` parameter is validated against the stock vaccines | `tasks/api/launch_vaccine_stock_archive.py` (3e B7) | Any string accepted; an unknown value or fIPV archived nothing → 400 when launching, no task created | No | No | Intended |

---

## 1. Blocking

### 1. ✅ DONE — Archive task returned the same round twice

- **Fix**: `tasks/archive_vaccine_stock_for_rounds.py` now calls `.distinct()` on `vax_rounds_qs`.
- **Cause**: the filter used `scopes__vaccine__in=...`. It joins reverse foreign keys, so one round came back once per
  matching scope. The second `VaccineStockHistory.objects.create` then broke
  `unique_together = ("round", "vaccine_stock")`.
- **Test**: `test_round_with_several_scopes_matching_one_stock_is_archived_once` in
  `tests/test_vaccine_stock_archive_task.py`.
- **Lesson**: this filter has several copies (see 3e, B4). Any copy without `.distinct()` has the same bug.

### 2. Review every business logic change (see the section "Business logic changes in this PR")

- **2a.** Go through each `BL-n` entry in that section and set its final status. Each one must end up either:
  - **intended**: confirmed with product where needed, *and* covered by a test that pins the new behaviour; or
  - **bug**: fixed in this PR, with a test that failed before the fix.
- **2b.** "Intended" changes that affect **existing data** need special care: legacy `nOPV2 & bOPV` scopes, already
  archived stock history, existing Configs. Their tests must use the legacy values, not only the new IPV/fIPV values.
- **2c.** The PR description must list every intended change (one line each, with its `BL-n` id) so reviewers and
  product can see them.
- **2d.** Any business logic change added later (including by the refactor in item 3) gets a new `BL-n` entry. The
  refactor in item 3 itself must **not** change behaviour beyond what's listed.

---

## 2. To do in this PR

### 3. Rebuild the vaccine logic around frozen dataclasses, in a `vaccines` package

**Goal:**

- `plugins/polio/vaccines/` (`vaccines.py`, `viruses.py`, `utils.py`, see 3d) becomes the single place that knows what vaccines and viruses exist and what a value
  means: its components, the stock it draws on, which viruses allow it.
- Everything else in the plugin uses its objects and functions instead of string constants, hand-written choice lists
  or local parsing.

**Why frozen dataclasses (and not `TextChoices`):**

- Each object declares its own attributes as keyword fields (`components=`, `stocked_as=`, more to come). There are
  no side tables and no positional `__new__` tricks, which `TextChoices` would need for extra per-member data.
- A `Vaccine` is **not** a string. The boundary is explicit:
  - **out** (DB, API, ORM filters, JSON): `vaccine.value`, or `[v.value for v in ...]` for `__in=` filters;
  - **in** (stored or submitted string): `get_vaccine(value)`, a strict lookup that raises `ValueError`.
- A `__str__` override would not make it behave like a string: `==`, `in`, dict lookups, `join`, `sorted`, json and the
  DRF encoder all ignore it. Only subclassing `str` would, and that is what was given up. So do **not** add `__str__`
  or `to_str()`: forgetting `.value` must fail loudly, not half-work.
- Equality and hashing use `value` only, so a `Vaccine` works as a dict key or in a set.
- Do **not** add a custom model field that returns objects from the database: it changes the type of every read and
  `values_list` across the plugin, for no gain. Fields stay `CharField`s with choices generated from the objects.

**What's left of the old API:**

- the lenient helpers in `vaccines/utils.py` (`normalize_vaccine_for_supply_chain`, `component_values`, …) and
  `SUPPLY_CHAIN_VACCINE_ALIASES`: removed in 3e (C1);
- the choice lists `VACCINES`, `INDIVIDUAL_VACCINES`, `VIRUSES` and their re-export through `plugins.polio.models`:
  renamed and removed in 3f;
- `VACCINES_BY_VIRUS` and `invalid_vaccines_for_virus`: removed in 4b.

**Rules for every step:**

- **Never rewrite a scope value with its stock view.** An `fIPV & nOPV2` scope stays `fIPV & nOPV2`. Only stock and
  supply-chain code works with the stocks a value draws on.
- **Convert at the boundary, nowhere else.** Code inside the plugin passes `Vaccine` / `Virus` objects around; `.value`
  is only written where a string leaves (ORM filter, serializer output, Excel export), and `get_vaccine` /
  `get_virus` only where one comes in.
- **No type-level separation between "any value" and "stock vaccine".** The guards are the field choices (stock
  vaccines only on stocks and VRFs) and explicit `has_own_stock` checks where stock code receives a value.
- **Imports go one way**, `utils` → `viruses` → `vaccines`, and no private name is imported across modules.
- **Import names, not the `vaccines` module**: `from plugins.polio.vaccines import vaccines` would shadow the many
  local variables called `vaccines`. Where an alias is clearer, use a short one (`as v`, as the tests do).
- **Migrations never import the package**: they keep their literal values.

#### 3a. `Vaccine` for single vaccines

> ✅ **DONE, then merged into 3b.** A first `TextChoices` for the single vaccines, superseded by the dataclass.
> `DOSES_PER_VIAL` was removed on purpose: it had no runtime caller, and the `vaccine_doses_per_vial` Config is the
> source of truth for presentations (BL-8 is still open for the IPV values the data migration writes).

#### 3b. One `Vaccine` dataclass for every vaccine value

> ✅ **DONE.** A single frozen `Vaccine` dataclass holds the 12 values. Each constant declares its components and the
> stock it draws on (fIPV → IPV); everything else (its single vaccines, the stocks it uses, whether it can be stocked)
> is derived from that.
>
> - **One class, not two.** A first design had a separate `ScopeVaccine` for scope values. The 5 single vaccines are
>   also 5 of the 12 scope values, with the same strings, so two types for the same thing would mix silently in dicts
>   and sets.
> - **A dataclass, not `TextChoices`**: see the reasons above. An intermediate `TextChoices` version needed side tables
>   for the per-value data.
> - **Rules are enforced when the constants are declared**: a combination's value must match its components, a
>   combination is never stocked, fIPV can only draw on a vaccine with its own stock. A wrong constant fails at import
>   instead of producing wrong stock figures.
> - **Stored values are written out literally** in the constants: they're a DB contract, and must stay readable and
>   grep-able.
> - **Choices are generated from the objects**, with unchanged values and order: no migration.
> - **No caller changed in this step.** `ScopeVaccine` and its string parsing were removed, and the public helpers kept
>   their exact behaviour as thin wrappers over the objects. They stay lenient (unknown values are passed through)
>   until 3e.
> - **Tests**: the old registry tests were rewritten, including a parity check against the previous string matching;
>   plus the string boundary and every declaration rule.

#### 3c. `Virus`

> ✅ **DONE.** Same pattern as `Vaccine`: a frozen `Virus` dataclass that carries the vaccines it allows (no
> restriction for the legacy `PV2`), constants named after the old virus strings, and a strict `get_virus`.
>
> - **The per-virus rule lives on the objects.** The hand-written per-virus lists are gone; the choices and
>   `VACCINES_BY_VIRUS` are generated from the objects.
> - **Labels are unchanged** from `develop`: aligning them with the frontend is BL-22.
> - **`validate_scope_vaccines` is written and tested, but the serializers don't call it yet** (4b). It reproduces
>   their current error message exactly, so the API tests keep passing after the switch. It validates user input, so
>   an unknown vaccine is reported as invalid instead of raising.
> - **The spec matrix test uses literal strings**, so it can't be derived from the code it checks.

#### 3d. Split the module into a `vaccines` package

> ✅ **DONE.** `vaccines.py` became `plugins/polio/vaccines/`: `vaccines.py` (`Vaccine`), `viruses.py` (`Virus`) and
> `utils.py` (helpers that need both, and the lenient layer). The tests mirror it in `tests/vaccines/`.
>
> - **Why**: the module held two dataclasses, the choices and the helpers. Splitting it before 3e keeps the later diffs
>   small.
> - **Pure move**: no behaviour change, `git mv` first so `git log --follow` keeps the history, same number of tests.
> - **`__init__.py` is empty**: callers import from the submodule that owns the name, so there's one way to import
>   each name.
> - **Shared test tables are duplicated** rather than put in a helper module: they're the spec, and should be readable
>   where they're asserted.
> - **After the move**, `combine` and `COMBINATION_SEPARATOR` were removed: nothing outside the package used them.
> - `VaccineMatrixTestCase` (`tests/models/test_campaign_models.py`) moves in 3e (C2), as its helpers are replaced.

#### 3e. Strict parsing, and every caller moved off the lenient helpers

*Merges what were separate steps: strict parsing, the raw-value helpers and model properties, the stock and
supply-chain code, the shared round filter (formerly item 5), and the matching parts of "remove the old API" and
"tests". They can't land separately: the lenient layer can only be removed once every caller has moved, and those
callers are exactly the model properties, the stock code and `filter_by_vaccine_name`.*

**Rules for the whole step:**

- Parsing is `get_vaccine(value)` / `get_virus(value)`, which raise `ValueError` on unknown values. For inputs that
  may legitimately be unknown (API parameters), `find_vaccine` / `find_virus` return `None` instead. There is no
  lenient fallback that parses arbitrary strings.
- **Blank values**: scope `vaccine` fields are `blank=True`, so `""` exists in the database (`get_vaccine("")` raises).
  `Campaign.virus` is nullable. Helpers that take raw values skip blanks explicitly; callers never call `get_vaccine`
  / `get_virus` on a blank value.
- **ORM filters take strings**: convert with `.value` right at the filter, e.g.
  `scopes__vaccine__in=[v.value for v in scope_vaccines_for(stock)]`. A `Vaccine` object passed to a filter fails or
  matches nothing.
- **Model properties keep returning strings**, sorted as today (`sorted(v.value for v in ...)`): they feed
  serializers, exports and `", ".join(...)`. Don't add new parallel properties (`supply_chain_*`, `stock_*`, …).
- **Production check, done on 2026-12-07** (prod only; staging data will be fixed by hand if needed). Every non-blank
  value in the 7 fields is known, so strict parsing can't fail on stored data (D1):
  - scopes only hold `mOPV2`, `nOPV2`, `bOPV`, `nOPV2 & bOPV`, plus 54 blank campaign scopes (none on rounds or
    sub-activities), so blank skipping is needed;
  - stocks and VRFs only hold `mOPV2`, `nOPV2`, `bOPV`: no `nOPV2 & bOPV` stock (BL-10);
  - viruses are all known; no campaign uses `PV2`, and 75 have no virus (42 live);
  - legacy `nOPV2 & bOPV` rows exist: 29 campaign scopes, 12 round scopes, 11 sub-activity scopes, 8 live country
    plans. These are the rows whose behaviour changes in BL-5, BL-6/7 and BL-13 to BL-15.

**Working method, for each place in Part B:**

1. Make sure a test pins today's behaviour for that place, including legacy values (`nOPV2 & bOPV`), fIPV,
   combinations, blank and unknown values where they can reach it. Add the missing ones and check they pass on the
   **current** code before changing anything.
2. Change the code. The same tests must still pass; a test that has to change is a behaviour change and needs a
   `BL-n` entry (or a decision below).

##### Part A — the `vaccines` package and its tests

> ✅ **DONE.** Strict helpers were added next to the lenient ones, so each place in Part B can switch on its own:
>
> - `find_vaccine` / `find_virus` return `None` for an unknown value, for inputs that may legitimately be unknown (API
>   parameters), without a `try`/`except` in every caller.
> - `individual_vaccines(values)` and `stock_vaccines_of(values)` turn stored values into what the model properties and
>   the stock code need. They skip blanks, raise on unknown values and remove duplicates.
> - `scope_vaccines_for_all(stock_vaccines)` finds the scope vaccines administered from several stock vaccines at
>   once, for filtering by a combination.
> - `Vaccine` has no ordering, so the helpers return objects in declaration order; callers that return strings sort
>   them.
> - Tests were written first.
> - Naming: a *scope vaccine* is any stored value (what scopes and country plans hold), a *stock vaccine* is a single
>   vaccine with its own stock (what stocks and VRFs hold). The helpers are named after these two terms
>   (`Vaccine.stock_vaccines`, `all_stock_vaccines`, `scope_vaccines_for`, `scope_vaccines_for_all`,
>   `stock_vaccines_of`) rather than after a verb such as "uses", "supplied by" or "draws on", so each name says which
>   model field its values belong to. `Vaccine.uses_stock_of` was dropped: `stock in vaccine.stock_vaccines` says the
>   same.

##### Part B — place by place

Do them in this order: B4 introduces the shared round filter that B5, B7 and B8 reuse.

| # | Place | Endpoint / entry point | Existing tests | Tests to add first | Change |
|---|---|---|---|---|---|
| B1 | `single_*` properties of `Campaign`, `Round`, `SubActivity` (`models/base.py`), through `split_combined_vaccines` | `GET/POST/PUT /api/polio/campaigns/` (`single_vaccines` field); campaign create/update, where the nOPV2 rounds check feeds the vaccine authorization email (`api/campaigns/vaccine_authorizations/utils.py` ~L60, `api/campaigns/serializers/campaigns.py` ~L247, ~L406) | `test_campaign_models` (4 legacy values only), `test_campaign_calendar` (1 legacy value). Nothing covered the nOPV2 check | ✅ Added: `SingleVaccinePropertiesTestCase` and `test_level_single_vaccines_lists` (`test_campaign_models.py`, also fixed a test asserting on the wrong campaign); `tests/api/campaigns/test_campaign_single_vaccines.py` (`single_vaccines` field, and the nOPV2 rounds check on create, update and across the country's campaigns, which had no test). Checked they fail when the splitting breaks | ✅ **Done.** The properties go through `single_vaccine_values` (`models/base.py`): `individual_vaccines`, values sorted as strings. `split_combined_vaccines` is gone; its other caller, the dropdown, uses `stock_vaccines_of` (the B3 change). Its tests: the legacy case moved to `IndividualVaccinesTestCase`, the others were already covered there. An unknown stored value raises (BL-23, tested) |
| B2 | `Campaign.supply_chain_vaccines_list`, read by `api/dashboards/supply_chain.py` ~L111 | `GET /api/polio/dashboards/vaccine_request_forms/` (destruction report window) | fIPV campaign (`test_vrf_destruction_report_window_is_closed_by_an_fipv_campaign`) | ✅ Added (`test_supply_chain_dashboards.py`, with shared helpers; the fIPV test now uses them and no longer asserts on the property): a legacy `nOPV2 & bOPV` campaign closes both the nOPV2 and the bOPV windows; a round scope (`IPV & nOPV2`) closes the IPV window; an `IPV & bOPV` campaign leaves the nOPV2 window open; an unknown stored value raises. Checked they fail when combinations aren't split and when every stock matches | ✅ **Done.** The dashboard checks the stock's vaccine against `stock_vaccines_of(campaign.vaccines_extended_list)`; `supply_chain_vaccines_list` is deleted. An unknown stored value raises (BL-23, tested) |
| B3 | Round dropdown, `single_vaccines_of` (`api/campaigns/serializers/dropdown.py`) | `GET /api/polio/campaigns/dropdown/` | 8 tests (combinations, fIPV, IPV + fIPV) | ✅ The oracle test, which compared the payload with `supply_chain_vaccines_list` and `normalize_vaccine_for_supply_chain`, is now `test_vaccines_of_a_mix_of_scopes` with literal values for both scope modes, so B2 can delete the property. Added `test_an_unknown_stored_value_raises`. Checked they fail when fIPV is no longer read as IPV | ✅ **Done.** The code changed in B1: the values of `stock_vaccines_of(...)`, sorted. An unknown stored value raises (BL-23, tested) |
| B4 | `RoundQuerySet.filter_by_vaccine_name` (`models/base.py` ~L291), and the shared round filter | None (no production caller) | IPV, mOPV2, duplicates, query count (`RoundQuerySetVaccineFilterTestCase`) | ✅ Added to `RoundQuerySetVaccineFilterTestCase`: fIPV filtered as IPV; a combination parameter matches only the scopes using all of its stock vaccines; a legacy `nOPV2 & bOPV` scope matches nOPV2, bOPV and itself; round scopes are ignored when the campaign uses campaign scopes; unknown and blank values match nothing. Checked they fail when the filter keeps only the first stock vaccine, and when it ignores the scope mode. Not pinned: the lenient parser also accepts a reordered, unspaced or padded combination (`nOPV2 & IPV`, `IPV&nOPV2`, ` IPV `), which strict parsing will reject (BL-21) | ✅ **Done.** New `RoundQuerySet.with_scope_vaccines(vaccines)`: rounds with a scope holding one of the given `Vaccine`s exactly, campaign or round scopes depending on the scope mode, each round once. B5, B7 and B8 reuse it. `filter_by_vaccine_name` is `find_vaccine` + `scope_vaccines_for_all(vaccine.stock_vaccines)` + `with_scope_vaccines`; a value that isn't exactly a stored one matches nothing (BL-21, tested). `with_scope_vaccines` has its own tests (exact match, several values, scope mode, each round once, no value) |
| B5 | `VaccineStockCalculator`, rounds eligible as of `end_date` (`models/base.py` ~L2354) | `GET /api/polio/vaccine/vaccine_stock/{id}/get_unusable_vials/?end_date=`, and the archive task (B7) | IPV, fIPV, IPV combination, bOPV ignored (`test_vaccine_stock_models`) | Legacy `nOPV2 & bOPV` round counted for the nOPV2 and bOPV stocks | `with_scope_vaccines(scope_vaccines_for(get_vaccine(stock.vaccine)))`. The query is a subquery inside `Exists`: check the `OuterRef` filters still compose |
| B6 | `_get_config_and_compute_stock_for_presentation` (`models/base.py` ~L2775) | `GET /api/polio/vaccine/vaccine_stock/doses_options/` | IPV key, missing key, no Config | None | Drop the fIPV normalisation and its comment (a stock is never fIPV); keep `.get()` |
| B7 | Archive task (`tasks/archive_vaccine_stock_for_rounds.py`), and the endpoint launching it (`tasks/api/launch_vaccine_stock_archive.py`) | `POST /api/tasks/create/archivevaccinestock/` | IPV/fIPV combinations, duplicate rounds, launch through the API | Legacy `nOPV2 & bOPV`; the `vaccine` parameter (IPV, fIPV, unknown) | Loop over `all_stock_vaccines()`, use `with_scope_vaccines`, `.value` for the `VaccineStock` lookups. `vaccine` parameter validated in the serializer (D3, BL-25) |
| B8 | `add_stock_history` command | `manage.py add_stock_history` | Includes legacy `nOPV2 & bOPV` | None | Same as B7 |
| B9 | Repository forms (`api/vaccines/repository_forms.py`): filter backend, `get_vrf_data` / `get_pre_alert_data` / `get_form_a_data`, `has_vaccine_module_input` | `GET /api/polio/vaccine/repository/` | IPV, fIPV, IPV combinations | Unknown `vaccine_name`; filtering by nOPV2 returns legacy `nOPV2 & bOPV` rows; a legacy row shows its nOPV2 and bOPV documents | Filter: single vaccine → values of `scope_vaccines_for(vaccine.stock_vaccines[0])`, combination → exact match, unknown → no result (D2, BL-24). Documents: `get_vaccine(obj["vaccine_name"]).stock_vaccines`. Listing: `all_stock_vaccines()` + `scope_vaccines_for`. Shorten the comment block (~L341-345). Product to confirm: an `IPV` row and an `IPV & bOPV` row of the same round show the same IPV documents; pin it with a test |
| B10 | Repository reports filter (`api/vaccines/repository_reports.py`) | `GET /api/polio/vaccine/repository_reports/` | fIPV, combination, IPV | Unknown `vaccine_name` returns nothing | `vaccine__in=[v.value for v in vaccine.stock_vaccines]` with `find_vaccine`; unknown → no result |
| B11 | `api/vaccines/supply_chain.py` ~L891 | Docstring only | — | — | Refer to `all_stock_vaccines()` |

##### Part C — cleanup

- **C1.** Remove the lenient layer from `vaccines/utils.py` once `grep` shows no caller outside the package: `as_vaccine`,
  `_singles_of`, `_stock_vaccines`, `_value_of`, the `Vaccine | str` types, `component_values`,
  `normalize_vaccine_for_supply_chain`, `scope_vaccines_for_individual_vaccine`,
  `supply_chain_vaccines_for_scope_vaccine`. Also `SUPPLY_CHAIN_VACCINE_ALIASES` (`vaccines/vaccines.py`, only its
  own test uses it), and the re-imports in `models/base.py` (`pm.normalize_vaccine_for_supply_chain` etc.). Delete
  `LenientStoredValueHelpersTestCase` and `test_the_supply_chain_aliases_are_derived_from_the_vaccines`.
- **C2.** Move the helper tests of `VaccineMatrixTestCase` (`tests/models/test_campaign_models.py`) to `tests/vaccines/`,
  rewritten against the new helpers: `test_scope_vaccines_for_*`, `test_supply_chain_vaccines_*`, `test_matrix_*`.
  (The `test_split_combined_vaccines_*` tests were handled in B1.)
- **C3.** Mark BL-23 to BL-25 done, and run the full suite.

##### Decisions

> ✅ **Decided on 2026-12-07: option (a) for all three**, after the production check showed no unknown stored
> value. Tracked as BL-23 (D1), BL-24 (D2) and BL-25 (D3).

**D1. An unknown value stored in a scope (B1).**

> Today, `split_combined_vaccines` splits any string on `&`, so an unknown stored value (a legacy or hand-edited row)
> just shows up as itself in `single_vaccines`, the campaign API and the nOPV2 check, and nothing fails. **(a) Strict**:
> `individual_vaccines` raises, so that campaign's endpoints return 500, and so does saving *any* campaign of the same
> country, because the nOPV2 authorization check reads every round of every campaign in the country. It's the
> cleanest code and surfaces bad data immediately, but it's only safe after the production check (and a data
> migration if rows are found). **(b) Skip and log**: the properties ignore unknown values with a warning, so nothing
> breaks, but the value silently disappears from `single_vaccines` (today it is shown) and the lenient behaviour
> survives in a new form. Recommended: **(a)**, with the production check done before merging.

**D2. An unknown `vaccine_name` filter on the forms repository (B9).**

> Today, an unknown value falls back to an exact match on the raw string: it returns the rows whose scope holds that
> exact string, which in practice is nothing unless such legacy rows exist. **(a) No result**: same visible behaviour
> for every value that doesn't exist in the DB, and consistent with the reports repository (B10) and
> `filter_by_vaccine_name` (B4), which already return nothing; the only loss is filtering on a legacy value outside the
> choices, which D1 rules out anyway. **(b) 400**: tells the client its parameter is wrong, but it's a new error
> response the frontend doesn't handle today, and the two other filters would need the same change to stay
> consistent. Recommended: **(a)**.

**D3. The `vaccine` parameter of the archive task (B7).**

> Today, the serializer accepts any string (`# TODO add choices`) and the task matches no round for an unknown value
> or for fIPV, so it "succeeds" and archives nothing. **(a) Validate in the serializer** against the stock choices
> (`INDIVIDUAL_VACCINES`): an unknown value or fIPV gets a 400 when launching, before any task is created; the client
> learns its mistake, and the task can parse strictly. **(b) Keep accepting anything**, with the task using
> `find_vaccine` and archiving nothing for an unknown value: no API change, but a typo still looks like a successful
> run with nothing archived. **(c) Strict in the task only**: the task fails in the background with a `ValueError`,
> which is the worst of both, since the launch returns 200 and the failure only shows in the task status.
> Recommended: **(a)**.

#### 3f. Rename the choice lists and switch the model fields

*Merges the field switch with the matching part of "remove the old API": renaming the lists breaks `pm.VACCINES` and
about 148 test lines, so the rename, the re-exports and the tests change together.*

Rename the choice lists so the name says where they're used:

```python
SCOPE_VACCINE_CHOICES = [(v.value, v.label) for v in ALL_VACCINES]       # today's VACCINES
STOCK_VACCINE_CHOICES = [(v.value, v.label) for v in all_stock_vaccines()]   # today's INDIVIDUAL_VACCINES
VIRUS_CHOICES = [(v.value, v.label) for v in ALL_VIRUSES]                # today's VIRUSES
```

| Field | Location | Choices |
|---|---|---|
| `RoundScope.vaccine` | `models/base.py` ~L154 | `SCOPE_VACCINE_CHOICES` |
| `CampaignScope.vaccine` | `models/base.py` ~L178 | `SCOPE_VACCINE_CHOICES` |
| `SubActivityScope.vaccine` | `models/base.py` ~L329 | `SCOPE_VACCINE_CHOICES` |
| `Campaign.virus` | `models/base.py` ~L747 | `VIRUS_CHOICES` |
| `VaccineRequestForm.vaccine_type` | `models/base.py` ~L1411 | `STOCK_VACCINE_CHOICES` |
| `VaccineStock.vaccine` | `models/base.py` ~L1566 | `STOCK_VACCINE_CHOICES` |
| `CountryPlan.vaccine` | `models/country_plan.py` ~L53 | `SCOPE_VACCINE_CHOICES` (see BL-4) |

- **Remove the old names** (`VACCINES`, `INDIVIDUAL_VACCINES`, `VIRUSES`) and their re-export: `models/base.py` imports
  them, so `plugins.polio.models` re-exports them and `pm.VACCINES` works. Code should import the new names from the
  `vaccines` package, not through `models`.
- **Tests**: about 148 places in 10 test files index into the old list, e.g. `pm.VACCINES[0][0]`
  (`grep -rn "VACCINES\[" tests`). Replace them with the constants' values:
  - `VACCINES[0][0]` → `MOPV2.value`
  - `[1][0]` → `NOPV2.value`
  - `[2][0]` → `BOPV.value`
  - `[3][0]` → `NOPV2_BOPV.value`

  This is mechanical. Check each file's indices against the **old** order (mOPV2, nOPV2, bOPV, nOPV2 & bOPV, …)
  before replacing. These tests write to the DB or compare API payloads: keep `.value`.
- Run `makemigrations --check` afterwards.
  - With identical values and labels there should be no migration.
  - If BL-22 is accepted, the virus label change creates an `AlterField` on `Campaign.virus`. It only touches
    Django's state, not the database schema.
- The branch isn't released, so fold any resulting change into `0258_alter_campaignscope_vaccine_and_more.py`
  instead of adding another migration.
- `VaccineStock.vaccine` has `max_length=30`, but stock values are 5 characters at most. Keep it as is: shrinking it is
  a schema change for no benefit.
- Nothing outside the polio plugin imports these names (checked with grep over the iaso repo). Re-check before deleting.

#### 3g. Replace literal vaccine strings with the constants

- `api/campaigns/vaccine_authorizations/utils.py` ~L60 and `api/campaigns/serializers/campaigns.py` ~L244 and ~L405:
  `"nOPV2" in r.single_vaccine_list` → `NOPV2.value in r.single_vaccine_list` (the property returns strings, 3e B1).
  - Before this PR these checks were `"nOPV2" in r.vaccine_names`, a substring search in a display string. The list
    check is a robustness improvement; behaviour is the same.
- `export_utils.py` ~L167: build the colour map from the constants (`{MOPV2.value: ..., NOPV2.value: ...}`), since it
  is looked up with the stored string.
- Repeat `grep -rnE "[\"'](mOPV2|nOPV2|bOPV|IPV|fIPV)[\"']" --include=*.py . | grep -v "migrations/\|tests/"`
  until only docstrings and the constants in `vaccines/vaccines.py` are left. Migrations must keep their literal
  values: never import the `vaccines` package in migrations.

#### 3h. Tests for the package (reference)

No work of its own: each step above lists its tests. This is where they live and what's covered.

The package's unit tests live in `tests/vaccines/` (`test_vaccines.py`, `test_viruses.py`, `test_utils.py`, see 3d),
all `SimpleTestCase`, no database. New tests go in the file matching the module they test.

**Covered so far** (3a–3d):
- stored values and order
- the string boundary (`IPV != "IPV"`), `get_vaccine` round trip and strictness, equality by value, immutability
- every `__post_init__` rule (combination value, components, no stock for a combination, `stocked_as` target)
- singles (each value equals `" & ".join(singles)`)
- `stocked_as`, `stock_vaccines`, `has_own_stock`, `scope_vaccines_for`, with a parity check against the old string matching
- scope and stock choices
- the lenient helpers (removed in 3e, C1)
- `find_vaccine`, `find_virus`, `scope_vaccines_for_all`, `individual_vaccines`, `stock_vaccines_of` (3e, Part A)
- `Virus` (3c): stored values and choices, parsing, the spec matrix, legacy `PV2` without restriction,
  `invalid_vaccines`, `validate_scope_vaccines`

### 4. Serializer checks

**Files:**

- `api/campaigns/serializers/campaigns.py`: `validate` calls `_validate_vaccines_against_virus` at ~L103. The helpers
  are `_submitted_scope_vaccines` (~L107), `_stored_scope_vaccines` (~L119) and `_validate_vaccines_against_virus`
  (~L129).
- `api/subactivities/serializers.py`: `_campaign_under_edit` (~L42), `validate` (~L53) and `create` (~L69).

**Tests:**

- `tests/api/campaigns/create/test_create_campaign.py`
- `tests/api/campaigns/update/test_campaign_update.py`
- `tests/test_subactivities.py`

#### 4a. Remove the one-query-per-round loop in `_stored_scope_vaccines`

- **Current**: `campaign.scopes.values_list(...)` is followed by `for round in campaign.rounds.all(): round.scopes.values_list(...)`.
  That is one query per round, and the loop variable reuses the name of the built-in `round`.
- **Target**: two queries at most, whatever the number of rounds:

  ```python
  CampaignScope.objects.filter(campaign=campaign).values_list("vaccine", flat=True)
  RoundScope.objects.filter(round__campaign=campaign).values_list("vaccine", flat=True)
  ```

- **Test**: optionally add an `assertNumQueries` check that doesn't grow with the number of rounds.

#### 4b. Use the shared validation helper

Both serializers call `validate_scope_vaccines(virus, new_values)` from 3c, and their local message building is
deleted.

Then remove what only those two serializers used (formerly part of "remove the old API"):

- `VACCINES_BY_VIRUS` (`vaccines/viruses.py`) and `invalid_vaccines_for_virus` (`vaccines/utils.py`)
- their tests: `InvalidVaccinesForVirusTestCase` (`tests/vaccines/test_utils.py`),
  `test_vaccines_by_virus_is_derived_from_the_viruses` (`tests/vaccines/test_viruses.py`) and the
  `test_invalid_vaccines_for_virus_*` / `test_matrix_*` tests (moved to `tests/vaccines/` in 3e, C2) that use them
- the API tests that build the expected message from `VACCINES_BY_VIRUS` (`tests/test_subactivities.py`,
  `tests/api/campaigns/create/test_create_campaign.py`, `tests/api/campaigns/update/test_campaign_update.py`): write
  the expected message out literally, as `ValidateScopeVaccinesTestCase` does

#### 4c. Make the "already stored" exemption work the same way in both serializers

- **Rule today**: only values that are *new* compared with what's already stored get checked, so legacy data can still
  be saved.
- **Campaign serializer**: "stored" means every scope of the whole campaign, campaign-level and round-level. An invalid
  value present on one round can therefore be added to any other round without being checked.
- **Sub-activity serializer**: "stored" means only that sub-activity's own scopes.
- **To do**: pick one rule and apply it in both serializers. Either per object (same campaign scope, same round, same
  sub-activity) or per campaign. Per object is stricter and probably what's intended.
- **Tests**: add one for the chosen rule. Also test that changing the campaign virus with no scope change still saves
  (existing behaviour).

#### 4d. Limit the sub-activity campaign lookup to the account

- **Current**: `_campaign_under_edit` (~L50) runs
  `Round.objects.filter(campaign__obr_name=campaign, number=round_number).first()`. It isn't limited to the user's
  account and includes soft-deleted campaigns. `create()` (~L75) uses the same unscoped lookup with
  `get_object_or_404`; that part was already there, but fix both together.
- **Target**:
  - filter on `campaign__account=<user account>` (the request user is in `self.context["request"]`)
  - filter on `campaign__deleted_at__isnull=True`
  - share the lookup between `validate` and `create`, so it runs once and gives the same result in both
- **Test**: two accounts with campaigns sharing the same `obr_name`. Validation must use the requesting user's
  campaign (and its virus).

### 5. Shared round filter and `RoundQuerySet.filter_by_vaccine_name`

Merged into **3e, B4**: the lenient helpers can't be removed while `filter_by_vaccine_name` still calls them, and
the stock code (B5, B7, B8) needs the shared filter.

### 6. Leftovers

#### 6a. `export_utils.polio_vaccines` return type

- **Where**: `export_utils.py` ~L158.
- **Change**: it now returns `vaccine_color.get(vaccine, OTHER_VACCINE_COLOR)` and never `None`, but the signature
  still says `-> Optional[str]`. Change it to `-> str`.
- **Behaviour change**: cells the calendar Excel export used to leave uncoloured now get the "other" orange. That
  includes legacy multi-vaccine strings like `"bOPV, nOPV2"`, since the caller passes the round's vaccines string
  (`export_utils.py` ~L74). Confirm this is wanted, or only fall back to orange for known `Vaccine` values.

#### 6b. Remove the "(section 5.3)" references

They refer to a planning document that isn't in the repo:

- `api/vaccines/repository_forms.py` ~L345 (code comment)
- `tests/test_vaccine_repository_reports.py` ~L215
- `tests/test_vaccine_stock_archive_task.py` ~L770, ~L806
- `tests/models/test_vaccine_stock_models.py` ~L210 (also mentions `IPV_VACCINE_TYPE_PLAN section 5.2/5.3`)
- `tests/models/test_campaign_models.py` ~L661, ~L718

Rewrite each one to state the rule directly (e.g. "fIPV draws on the IPV stock"), or drop it.

---

## 3. When the frontend PR lands in this branch

### 7. End-to-end checks on the combined branch

- **7a.** The Vaccines picker in campaign creation and editing only lists the vaccines allowed for the selected virus,
  and matches the spec matrix above.
- **7b.** Changing the virus clears a selected vaccine that is no longer valid.
- **7c.** `js/src/domains/Campaigns/Scope/ScopeInput.tsx` (~L61) selects `'nOPV2'` by default. On a PV1/PV3/WPV1
  campaign, a user who clicks districts without choosing a vaccine would create an nOPV2 scope, which the new backend
  check rejects with a 400. The default must be valid for the virus (e.g. the first allowed vaccine).
- **7d.** The frontend virus table must match `Virus.allowed_vaccines`. With the `Virus` objects in place, expose it from
  the API (e.g. an options endpoint returning each virus with its label, allowed scope vaccines and their components),
  so the frontend has no copy to keep in sync. If it stays copied in TypeScript, don't test the match by regex-parsing
  the `.ts` file from Python; an earlier iteration did that and it was fragile.
- **7e.** Calendar and scope-map colours: all new vaccines currently share `OTHER_VACCINE_COLOR`, so scopes with
  different new vaccines look the same on the scope map. Check with product whether that's acceptable.

---

## 4. Future (out of scope for this PR)

### 8. Move IPV/fIPV out of Campaign Type

- The ticket asks for IPV and fIPV to stop being campaign types (`CampaignType` model, `models/base.py`) and for
  existing campaigns that use them to be migrated, so the vaccine is stored in the Vaccines (scope) field.
- This is postponed for business reasons and should get its own ticket. Don't do it in this PR.

### 9. Reject unknown vaccine filter values with a 400

- Today an unknown `vaccine_name` on the forms repository (BL-24), the reports repository and
  `RoundQuerySet.filter_by_vaccine_name` returns no result. An error message would be preferred, so the client sees
  its mistake (typo, stale bookmarked URL).
- Kept as is in this PR to avoid a new error response. Change the three together, and check how the Repository pages
  display a 400 on a filter.
