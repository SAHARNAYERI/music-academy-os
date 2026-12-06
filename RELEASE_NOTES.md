# 1.13.0 — Operations Copilot (2026-10-17)

- New bundled Qwen3.5-2B Q4_K_M, verified pinned GGUF; same CPU-only local runtime.
- Relevant-record retrieval, accent/contact matching, daily availability and date hints.
- Typed dependent actions and atomic registration + duration-based class scheduling.
- New reviewed class completion, receipt reporting/confirmation/rejection and manager views.
- Reject unsupplied fees/durations, generic invented names, ambiguous people and unknown IDs.
- Generated receipt timestamps do not invalidate otherwise identical reviewed effects;
  business-field changes still fail stale/effect checks.
- Readable money and plan steps, expandable exact changes, session context and built-in help.
- Existing data, accounts and licenses preserved; schema remains 14.
- No weight fine-tune, student web portal, cloud AI or concurrent server added.

# 1.12.0 — Daily Conductor (2026-10-17)

- New default daily workspace: live class timeline, real hourly activity, actionable evidence.
- Per-account pin/snooze/dismiss with stale-evidence checks; no accounting side effects.
- Exact pending-report review and received-money allocation; current-date net collection.
- Profile/outcome/closeout shortcuts and immediate Copilot attention query.
- Explicit present/absent/excused class outcomes; preserve historical fee snapshots.
- Nocturne Gold dark and Porcelain Ledger light presets, EN/FR, compact scrolling.
- Schema 14 migration preserves records with a pre-upgrade safety snapshot.
- Existing licensing and offline bundled model retained. No online portal/server added.

# 1.11.0 - Manager operations

- Seven independent weekday schedules, short days, two opening periods and dated overrides.
- New lessons and available slots respect configured daily periods; existing classes are flagged rather than silently changed.
- Manager desk separates net debt, account credit and receipts awaiting confirmation.
- Pending receipt editing/rejection, explicit received-money confirmation and allocation preview.
- One receipt can settle multiple invoices/classes, with partial amounts, credit and replay protection.
- Existing received money can be allocated without creating another receipt. Database guards enforce shared receipt capacity, student/currency identity and charge limits.
- Schema 13 migration preserves previous data and creates a pre-upgrade snapshot.
- Direct entry, imports, exports, outcomes, backups, Trash and licenses remain available.

Music Academy OS 1.10.0: manager-confirmed class start/completion/cancellation/reopening,
editable actual start, minutes and agreed fee, explicit overtime and monthly-included choices,
atomic charge correction preserving received money as credit, native end-of-class reminders,
recoverable student/class deletion, backed-up owner-only permanent deletion and signed
pasteable activation codes. Schema 12 preserves existing data and creates an upgrade snapshot.
Read CLASS_RECOVERY_GUIDE_FA.md. Discount codes and signed activation codes are distinct.

Music Academy OS 1.9.0: live finance/attendance/week-volume analytics with native clickable
charts, reliable calendar/list action selection and visible valid-state controls, start-plus-minutes
class entry, and installer desktop/Start menu choices with launch-on-finish. Taskbar option is
a guided manual Windows pinning step, not automatic pinning. Read ANALYTICS_GUIDE_FA.md.

Music Academy OS 1.8.0: a focused Today workspace, reviewed group class closeout,
explicit academy billing rules, teacher absence planning and conflict-aware three-slot moves,
valid/problem import separation, safe latest-action undo, actionable management signals,
explicit work preferences and two new coordinated light/dark presets. Large-file parsing runs
outside the UI thread; hidden pages refresh when opened. Read FOCUS_GUIDE_FA.md.

Music Academy OS 1.7.0: student-first multi-day weekly editor, named post-class and
month-end suggestions, actual-duration review with explicit overtime/full/no-charge decisions,
linked session payments with exact paid/unpaid counts, fixed recurring monthly tuition and
student profile/finance navigation from calendars, tables and uniquely identified chat names.
Schema 11 upgrades preserve existing records and create a pre-upgrade safety snapshot.
See FOLLOWUP_GUIDE_FA.md for the workflows and accounting boundaries.

Music Academy OS 1.6.0: redesigned Academy Command Deck, compact navigation, live task panel, animated decorative waveform and native day/week calendar with reviewed drag moves (one class or future weekly series). Includes 1.5 closure and theme improvements. See COMMAND_DECK_GUIDE_FA.md.

Music Academy OS 1.5.0: academy closures with affected-student review, safe batch attendance, closure-aware slot suggestions, package reminders, next-class countdown, three new presets and corrected light/dark/text colors. See CLOSURES_DESIGN_GUIDE_FA.md.

# Release 1.4.0 — 2026-10-07

- Saved weekly rules prepare an eight-week rolling calendar; optional end date.
- One-off cancellation and moves stay exceptions; future-series edits are atomic.
- Device-clock states stay separate from confirmed attendance.
- Linked make-up classes, duration adjustment, and daily attendance/payment/preparation actions.
- Copilot tools for weekly rules and make-up classes, reviewed before commit.
- Schema 10 safety migration and backup compatibility.

# Release 1.3.0 — 2026-10-07

- Deterministic EN/FR/Persian read shortcuts for daily, weekly, monthly, weekday and named-student agendas; finance and student facts are grounded in saved records.
- Copilot read results appear in chat as well as result tables. Native orbit animation, elapsed processing status and Stop support local model requests. Late cancelled results never become writes.
- Full student workspace with a selected month, attendance/cancellation history, unpaid invoice allocations, account balance, active plan terms and direct class/payment actions.
- Schedule day/week/month views, search, student defaults, available slots and atomic weekly series.
- Finance receipt/charge/debtor/attended-hour views, payment trend/method charts, currency/period filters and dashboard links to the specific financial view.
- Wider import columns, expandable matching, explicit currency guidance and profiles-only import. Bounded XLSX reading supports missing worksheet dimensions.
- Appearance controls grouped into three tabs with root-window preview; selecting a built-in background removes the previous custom wallpaper. Academy and data settings are separated into focused tabs.

# Release 1.2.0 — 2026-10-07

Conversational student snapshots with real attendance, void-aware payment totals and separate currencies. Grounded EN/FR/Persian registration, a single reviewed group action for up to 200 students, name clarification follow-ups, and file/list intake directly from Copilot.

Smart Intake adds editable cells, explicit column mapping, title-row/header recognition, multi-sheet selection, pasted tables and drag/drop. Membership checkout shows USD35/month for 1/3/6/12 months; discount codes select their own duration and reduce the quote to zero. Offline publisher-issued signed licences remain required; no card payment is simulated. Gift ledger migration preserves used codes. Navigation is grouped and Orbit Atelier is available.

Previous release history follows.

# Music Academy OS 1.1.0

See UPDATE_GUIDE_FA.md for the latest changes and FINANCE_EXCHANGE.md for the
reviewed import/export contract. Setup is now five compact steps with an emerald
and gold login. Short PINs coexist with existing long passwords. Core settings
and licence screens are visible; paid licences show days remaining.

Student fee/duration preferences, quick session packages, payment methods, atomic
corrections, reviewed Excel/tabular imports, backup schedules/history, recoverable
factory reset and bank reconciliation are included. Custom wallpapers now work
with Slate and light themes. Academy name and logo apply to the workspace and
Qt window icons. Schema 9 migration preserves prior workspaces and licences.

The installer includes the same verified Qwen model and CPU runtime. MoneyGuard
consumer compatibility is pending its actual import schema. Backups run while
the owner has the application open; missed schedules run at the next opening.

## Prior release notes

# Music Academy OS 1.0.0 — Phase 8

This is the final local presentation release, with an English/French per-user
Windows x64 installer and complete bundled CPU AI. It does not require Python,
Ollama, separate model installation or an internet connection on customer machines.

Added owner, manager and view-only accounts; salted PBKDF2 passwords; temporary
login lockout; 15-minute idle lock; one-use rotating owner recovery; authoritative
SQLite access restrictions; and actor attribution for new audit records. Unsaved
form drafts are discarded on automatic locking; saved records are retained.
Only one process can open each workspace. Existing schema 1–7 workspaces migrate
to schema 8 with a pre-upgrade SQLite snapshot; backup restore requires the owner
and a new login. Passwords protect app access, not raw SQLite files.

Added 30-day full-feature trial, protected per-Windows-user state and academy-bound
Ed25519 offline license activation. Trial expiry disables business changes while
retaining browsing, exports and backup. Publisher license desk is a separate owner
kit, never a customer component. All current plan names expose the same functions.
No invented prices, payment gateway, online renewal or tamper-proof DRM.

Dashboard now adapts to laptop widths: KPI cards reflow and Student 360 opens on
click when there is insufficient room for a permanent side panel. Existing brand
settings and name/logo branding remain editable. EN/FR remain the only UI languages;
the assistant also interprets basic Persian requests with review before writes.
The compact model can misunderstand complex requests and does not have unlimited
abilities: its action catalog limits it to implemented application operations.

Installer/uninstaller preserve the separate academy data folder. The installer is
unsigned. No signing certificate or payment-provider credentials were provided.
Testing is on the current Windows 11 x64 machine, not a clean VM or every laptop.
See VALIDATION.md for evidence and AI_BUNDLE.md for measured AI hardware use.


## 100% gifts — three or six calendar months

Six private codes are supplied separately to the publisher: three per duration.
The customer opens License > 100% gift code, enters the code and saves a
.academyrequest file. The preview computes duration and amount due 0; it clearly
states pending activation. PublisherDesk > Redeem gift request validates the code
against its private ledger and issues a signed academy-bound Signature license.
The customer imports that .academylicense. No credit card or payment is taken.
The code can be redeemed for exactly one academy in the one authoritative ledger;
re-exporting for that same academy returns the original license without adding time.
Concurrent redemption for different academies is rejected. Calendar end dates
are the anniversary minus one day; month-end dates clamp to the destination month.

Keep gift-ledger.sqlite3 with the publisher key, maintain one live ledger, and
back up both after redemption. Never ship that ledger or the raw private codes.
Restoring an old publisher ledger can undo consumption history; offline copies
cannot provide globally synchronized, instant customer self-redemption. That
requires an activation service. This release uses a reviewed request/license flow.
