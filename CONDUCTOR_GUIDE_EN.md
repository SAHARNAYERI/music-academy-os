# Daily Conductor — 1.12.0

Back up in Import & backups, close the application, and run the 1.12.0 installer.
Your existing login, academy and records remain. Schema 14 creates a safety snapshot
before migration. Python, Qt and the offline model are included in the Windows build.

Open Today · Conductor (Ctrl+1). Ctrl+2 opens Schedule. The class date picker changes
the timeline only; decisions and balances always refer to the current academy-local
date. Check the device clock and academy timezone. There is no independent time server.

## Classes

Opening periods follow weekday hours and date overrides. The hourly chart counts
scheduled class starts, not confirmed attendance or forecast revenue. Click an hour
to select its first class. Double-click a student's name for their full profile;
double-click another class cell or choose Record / change outcome for its lifecycle.

The clock distinguishes upcoming, in progress, overdue for confirmation and recorded
finished/cancelled classes. It never records attendance or charges by itself. Review
actual minutes, attendance (present/absent/excused), billing and fee explicitly.
Absence-policy defaults are suggestions. Corrections require reasons and preserve
financial history; genuine receipts remain available as credit. Updating a student's
tariff does not rewrite an existing class's snapshotted rate.

## Decisions

The queue combines class review, closures, teacher absence, make-up, package and
month-end signals with pending receipt reports, received-money allocation and actual
net balances. Each item explains its evidence and opens a relevant next action.
Multiple review reasons for a single class are merged. Search names, reasons or
payment references, filter categories, and load another 80 rows in long lists.
No suggestions is not a guarantee that every source record or account is correct.

Pin, snooze for one hour/24 hours/a week, or dismiss with a reason. Preferences belong
to the current account. Deferred items can be restored. Changed evidence reactivates
a decision. Attention preferences never change attendance, settle debt or receive money.
Viewers can inspect profiles but cannot change records or reminder preferences.

## Receipts and balances

Record a payment to review creates a report, not money in the ledger. Transfers to
verify opens the exact pending report. Check student, amount, currency, reference and
allocation, then explicitly confirm actual receipt. Confirmation is performed by the
manager, not a connected bank. If the source changes during review, reopen the report.

Money already received but not allocated is offered for allocation to invoices/classes.
Do not record it as a second receipt. Net to collect sums positive active account
balances, excluding future-dated and other-currency ledger entries and trashed or
archived profiles. One student's credit does not offset another student's debt.
Pending reports retain their own currency and reference and do not reduce balances.

## Copilot and appearance

Use What needs attention? for an immediate database-backed answer without model
generation. Today/week/finance shortcuts remain available. Free-form model responses
can be incorrect; preview writes before approval. Copy daily brief copies the selected
agenda date and today's decision summary to your clipboard.

Brand Studio includes Nocturne Gold (dark) and Porcelain Ledger (light), alongside
existing editable presets. Sample screenshots use an isolated fictional academy.
See MANAGER_GUIDE_EN.md for the existing hours, receipts and allocation workflows.

## Boundaries

This is a local offline manager release. It does not add student web accounts,
server synchronization, chat, online delivery notifications, live banking or every
large-academy roadmap feature. Do not share the SQLite file for concurrent branch use.
The installer is unsigned. Validation is on one Windows machine, not a full device
matrix. See VALIDATION.md and release-validation-v22.json for the measured checks.
