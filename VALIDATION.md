# Release 1.13.0 validation — 2026-10-17

320 tests passed in 51.60 seconds. Ruff lint and format checks passed.
Tests cover typed backward dependencies, complete rollback on conflicts, real receipt
report/confirm flows, delayed review, stale monetary changes, viewer restrictions,
recent/large-directory retrieval, accent/contact matching, ambiguous and generic
names, explicit money/duration fields, current-date balances, weekday/date context,
pronoun follow-ups, major-unit review text and local workflow help.

The Qwen3.5-2B Q4_K_M candidate passed 8/8 synthetic scenarios.
The previous Qwen2.5-1.5B model passed 6/8 with the same application
source fingerprint (515bbcc675aaf8fc0efb2a1740eeaf65d1bdaa12272583fe5e25f8f579378ac5). This is a small application scenario
set with structured-output constraints and curated examples, not a general model
accuracy benchmark or a claim of perfect free-form understanding. Full requests,
outputs, errors and timings are in release-validation-v23.json.

The actual Qt chat -> model worker -> reviewed two-step registration/scheduling ->
atomic commit flow passed with exact name, fee, instrument and created-person ID;
no charge was posted before a class outcome. Pronoun follow-up, direct help and
animation shutdown passed. End-to-end time: 20.01 seconds on 13th Gen Intel(R) Core(TM) i7-13650HX.
Peak model-server working set: 2036.7 MiB; this excludes
the parent UI and OS. No clean 8 GB device was tested. Direct routine queries skip
generation; the newer model can be slower than the previous model.

Synthetic backend load: 5,001 students / 15,000 ledger entries. Relevant-profile
retrieval: 0.0397 seconds; manager debt view: 0.0145
seconds with 50 visible rows and correct totals over 5,000 accounts. One Windows
workstation; excludes file parsing, model generation and network/concurrent use.

Native screenshots reviewed: EN dark/light, FR, compact 1120x780 and dependent-plan
review. Displayed financial values use major currency units. Complete record audit
details remain available through a separate toggle. Test records are fictional.

Frozen/installed application, actual bundled model, entry, desktop shortcut,
obsolete built-in model cleanup, uninstall and retained-data checks are recorded
in release-validation-v23.json after the isolated QA installation. The customer's
real academy database and publisher keys were not modified by these checks.

This is NOT a weight fine-tune. Local instructions, curated examples, retrieval and
deterministic validation were added; no customer records were used for weight training.
The signed publisher licensing model remains unchanged. Limits: unsigned installer,
one Windows machine rather than a device matrix, no vision model, student portal,
live banking or multi-branch concurrent server. Model-generated plans require review.

# Release 1.12.0 validation — 2026-10-17

292 tests passed in 48.15 seconds. Ruff lint and format checks passed (174 files).
The suite covers the new evidence queue, isolated per-account reminder preferences,
expiry and stale-evidence guards, viewer permissions, real pending payment reports,
as-of currency/void/trash filters, paid-but-unallocated balances, read-only Copilot
attention queries, profile and report routing, attendance corrections, migration
and preservation of historic class fee snapshots. Existing regression tests remain.

Rendered and inspected: EN dark/light, FR, compact window, receipt-filtered pages
and class outcome forms. Class forms scroll with a fixed Save/Close footer.
Overview and Copilot use the same Conductor evidence feed. Device time alone does
not write attendance or financial charges.

Synthetic load on this workstation: 5000 profiles, 15000
ledger records, 10000 decisions. Backend snapshot:
0.1243 seconds; offscreen Qt page construction and initial
event processing: 0.1615 seconds. First 80 rows,
load-more to 160 and exact name filtering were checked. This excludes parsing and
model generation, and is not a network, concurrent-user or universal latency claim.

Final frozen application, real bundled-model, installed launch, shortcut and
uninstall/data-retention evidence is stored in release-validation-v22.json.
The installer uses a separate QA identity for its install/uninstall check; tests
and screenshots use isolated data. The user's real academy database was not edited.

Limitations: one Windows machine rather than a clean VM/device matrix; unsigned
installer; small-model answers require review; no student portal, chat, live bank
connection or concurrent multi-branch server in this release. The wider academy
roadmap is not represented as fully implemented. Offline publisher signing keys
and the redemption ledger are not in the customer package.

# Release 1.11.0 validation - 2026-10-12

270 tests passed in 43.94 seconds. Ruff lint and format passed.
Frozen executable, entry and real bundled AI checks passed in an isolated workspace.
New tests cover pending/confirmed/rejected receipts, partial/shared allocations,
credit, duplicate and stale confirmation, currency/student/capacity guards, voids,
Trash, viewer permissions, independent weekdays, breaks, date overrides and migration.
With 5000 synthetic students and 15000 ledger entries, backend balances took
0.0129 seconds on this machine. This is not a UI or network benchmark.
See release-validation-v21.json for the final installer evidence and limits.

# Release 1.10.0 validation — 2026-10-08

254 tests passed in 38.38 seconds. Ruff lint and format checks passed.
New checks cover explicit start/completion, fixed fee snapshots, overtime, actual minutes,
repeat completion without duplicate charges, paid cancellation/reopening with retained cash,
conflict rollback, Trash restoration, backed-up permanent deletion, preservation of make-up
classes, prevention of regenerated deleted weekly occurrences, pause/resume of monthly
billing, schema-11 data migration, free classes, native end-of-class notifications, background
file import after prompt dismissal, and signed activation via the actual membership page, and distinct safe RESET/DELETE confirmations.
Reapplying an activation envelope cannot extend its dates; another academy is rejected.

The real bundled model returned and committed Clara Dupont with an exact EUR25 fee in
8.06 seconds, including animation completion and a deterministic finance shortcut.
With 1,000 synthetic profiles, import inspection/commit measured 0.027/0.025 seconds,
suggestions 0.009 seconds and mean dashboard refresh 0.018 seconds. This benchmark
excludes parsing and model generation and is specific to this Windows machine.

Native dark/light class, Trash and compact checkout screens were rendered and inspected.
The compact checkout now scrolls instead of compressing labels and inputs over one another.
Final installer, installed runtime/model, shortcut cleanup, uninstall and data retention
results are recorded in release-validation-v20.json after the dedicated QA installation.

Limitations: one Windows machine rather than a clean VM/device matrix; unsigned installer;
a small-model scenario sample cannot establish general accuracy. MoneyGuard has no supplied
consumer contract. The publisher signs licenses and uses a single local redemption ledger;
the offline customer app never embeds the signing key or invents a paid entitlement.

# Release 1.9.0 validation — 2026-10-08

239 tests passed in 36.13 seconds. Ruff lint/format checks passed.
New native click checks cover exact student profile dispatch, retained calendar selection,
move/cancel dialog entry, actual duration changes, all four attendance states, make-up entry,
disabled empty selection, real EN/FR profile construction, minute entry/edit synchronization,
chart routes and currency/void filtering. Installer option contracts are checked; final
silent install verifies the desktop shortcut is created and removed with the QA installation.
Interactive finish choices use the documented native NSIS Modern UI controls; their Windows
wizard is not verified through native UI automation. Taskbar checkbox opens pinning guidance,
not automatic taskbar pinning.

The real bundled model produced a reviewed Clara Dupont / EUR25 registration in 7.69s;
its routine finance shortcut and animation lifecycle also passed. With 1,000 synthetic
profiles plus demo lessons, inspection took 0.031s, commit 0.027s, suggestions 0.008s and
mean redesigned dashboard refresh 0.017s on this Windows machine. Measurements exclude
file parsing and model generation and are not a universal performance guarantee.

Native light/dark analytics, calendar actions and minute-entry dialogs are visually inspected.
Final isolated installed startup, bundled model, uninstall, shortcut cleanup and retained
schema-11 records are recorded in release-validation-v19.json. This is not a clean VM or
multi-device compatibility matrix. Installer remains unsigned.

# Release 1.8.0 validation — 2026-10-08

232 tests passed in 37.14 seconds. Ruff lint and format checks passed.
New checks cover atomic group closeout, repeat-charge protection, explicit rules,
late-cancel boundaries and reviewed charges, scoped undo with actor/revision checks,
financial undo rejection, valid/invalid row separation, duplicate-payment isolation,
teacher absence suggestions and slot/move restrictions, future-only slot suggestions,
EN/FR dialogs, partial-import opt-in, lazy page refresh, preset validation and background
file parsing without premature database writes. Existing regression checks are retained.

The real bundled model produced a reviewed Clara Dupont / EUR25 registration through
native Copilot in 8.12 seconds. The deterministic finance shortcut and animation lifecycle
also passed. One bounded scenario does not establish general model accuracy.

Native Today light/dark, group closeout, import, rules, signals and teacher-availability views
were inspected at 1366x768. With 1,000 synthetic student profiles plus the demo schedule,
import inspection took 0.033s, commit 0.027s, suggestions 0.008s and mean dashboard refresh
0.014s on this machine. These measurements exclude disk file parsing and model generation.

Final installed startup, actual bundled AI, isolated uninstall and retained database checks
are recorded in release-validation-v18.json. This is a Windows 11 x64 machine, not a clean
VM or a multi-device compatibility matrix. Installer is unsigned; there is no live payment
provider, server-wide coupon enforcement, or verified MoneyGuard consumer contract.

# Release 1.7.0 validation — 2026-10-07

216 tests passed in 35.26 seconds; Ruff lint and format checks passed. New checks cover
multi-day student scheduling, transactional conflict rollback and preservation of past attendance,
actual versus scheduled overtime, idempotent reviewed charges, partial/exact session payments,
overpayment rejection and paid-charge correction protection, fixed monthly tuition changes,
named month-end reminders, today's work preceding old review backlog, native identity links,
Copilot preview/apply of reviews and payments, deterministic paid-session counts, and an actual
schema-10 structure migration with records, journal and a pre-upgrade snapshot preserved.
Existing gift tests cover concurrent redemption for two academies (only one succeeds), invalid-code
rejection and re-export without extending an already issued licence.

Native light/dark weekly, post-class, student-finance and suggestion dialogs were visually reviewed.
The real bundled model delivered a reviewed exact-name/EUR25 registration through the native
Copilot UI in 7.92 seconds. This bounded sample does not establish general model accuracy.
Final isolated installer, installed startup/model, uninstall and data-retention evidence is stored
in release-validation-v17.json. Verification is on this Windows 11 x64 machine, not a clean VM.

## Previous release 1.6.0 validation

203 tests passed in 34.06 seconds with exit code 0; Ruff lint/format passed.
The redesigned command deck and compact shell were inspected in light/dark at 1366x768.
Calendar tests cover closed-date rejection, conflict rollback, reviewed drag proposals without
immediate writes, future weekly changes preserving single-session exceptions, and real dashboard
navigation. The final real bundled Copilot UI completed a reviewed exact-name/EUR25 registration
in 8.17 seconds. See release-validation-v16.json for final isolated installer validation.

## Previous release 1.5.0 source checks

199 tests passed in 34.07 seconds with exit code 0; Ruff lint/format passed.
New checks cover closure date validation, affected students, preservation of running and
confirmed classes, safe atomic batch attendance, closure-aware slot suggestions, evidence-based
session-package reminders, native closure dialogs, preset validation and actual rendered light
versus dark wallpaper pixels. Light/dark and closure workflows were visually reviewed at laptop size.
The real bundled Copilot UI delivered a reviewed, exact-name and EUR25 student registration in
7.97 seconds; this sample does not prove general model accuracy.
Closures are explicitly configured, not fetched from national calendars.

## Previous release 1.4.0 evidence

191 regression tests passed in 34.32 seconds with clean test process shutdown.
Ruff lint and format checks passed. New coverage includes rolling weekly generation and end dates,
idempotency, cancellation/move exceptions, atomic future-series rollback and audit preservation,
pausing without rewriting past attendance, unique linked make-up classes, precise clock boundaries,
unrecorded attendance after time expiry, exact invoice allocation reminders, currency separation,
duration review without automatic charging, viewer write protection, native UI actions, reviewed
Copilot weekly writes, and an actual schema-9 structure upgrade to schema 10 with a safety snapshot.

The real bundled model delivered a reviewed registration with the exact supplied name and EUR25
fee in 7.33 seconds. Explicit fees in supported single-student English commands are constrained
to the user's supplied numeric value and currency. This is bounded grounding, not a general model
accuracy guarantee. Native laptop and dialog captures were inspected. Final standalone installer
evidence is in release-validation-v14.json. Verification is on this Windows 11 x64 machine.

## Prior release 1.3.0 validation — 2026-10-07

174 regression tests passed in 30.70 seconds. Ruff lint and format checks passed.
New regression coverage includes direct multilingual agenda/finance queries, explicit dates and
weekdays, month-based attendance and allocated invoice balances, currency separation, recurring
lesson defaults, reviewed profiles-only imports, XLSX files without worksheet dimensions,
actual window background/font preview, ignored late results after Copilot cancellation, and
cross-category model tool availability. Closing a window now stops its background timers.

A real bundled-model request was received by the Qt chat UI in 6.92 seconds, previewed before
commit, and registered the exact requested student name and EUR25 lesson fee after confirmation.
Animation lifecycle and finance shortcuts without model execution were verified in that scenario.
Native page captures were inspected at 1640x1020 and 1366x768. Source and installer evidence is
recorded in release-validation-v13.json.

Verification is on this Windows 11 x64 machine, not a clean VM or every laptop. A small model
scenario sample is not a general accuracy claim. No payment-provider account or MoneyGuard
consumer schema was available. Installer is unsigned.

## Prior 1.2.0 validation

151 regression tests passed in 37.10 seconds. Full source checks include exact-name EN/FR/Persian chat registration, atomic 30-student plans, rollback, factual attendance, voided payments, currency separation, name ambiguity, editable imports, title rows, multiple worksheets, USD quotes and 1/3/6/12-month single-academy codes with legacy redemption-history migration.

Standalone application, model and installer evidence is recorded in release-validation-v12.json. Verification is on this Windows 11 x64 machine, not a clean VM or every laptop. A small model scenario sample is not a general accuracy claim. No payment-provider account or MoneyGuard consumer schema was available. Installer is unsigned.

Real source-model scenarios passed: EUR25 registration (6.16s), attendance/payment lookup (1.14s) and a three-student group plan (10.69s).

Final checks also cover handled chat errors for viewer/expired accounts and explicit rejection of oversized model input.

Final checks also cover handled chat errors for viewer/expired accounts and explicit rejection of oversized model input.
