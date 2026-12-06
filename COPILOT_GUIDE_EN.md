# Operations Copilot — 1.13.0

Back up, close the previous app and run the 1.13 installer. Existing records,
login and signed license remain. Schema stays 14. Ctrl+J opens Copilot, Ctrl+1
Daily Conductor and Ctrl+2 Schedule. The verified Qwen3.5-2B Q4_K_M text-only model
is included; no separate model installation, cloud account or GPU is required.

## Ask, review, execute

Use today's/week's classes, debtors, pending receipts, absences, unreviewed classes
and Needs attention shortcuts for immediate database-backed answers. Student names
in replies link to profiles; double-click result rows to open the student. Totals,
row counts, currencies and date basis are explicit. Future-dated receipts and pending
reports are not treated as money already received in current student balances.

Examples (substitute your real names, date, class IDs and amounts):

- Register a new student named Maya Ellis for Piano with a lesson fee of 35 EUR.
- Register a new student named Maya Ellis, then book a 50-minute class with Sarah
  Chen on 2026-11-02 at 10:00.
- Élodie Martin says she sent 50 EUR today, reference BANK77.
- Confirm receipt report #8 and allocate it.
- Class #7 finished. The student attended for exactly 75 minutes.
- Show debtors with at least 100 EUR.
- How do I import an Excel file?

Registration and scheduling can be one atomic reviewed plan. A later step references
the actual ID created by the earlier step. It does not predict a database ID.
Scheduling conflicts roll back the entire preview. Duration-based fees use the
profile rate/duration and existing class fee snapshot: check the calculated class
fee in the summary. A reported transfer stays pending until manager confirmation;
there is no live bank verification. Class completion requires an actual duration,
checks future dates and uses the academy's billing/absence policy by default.
Corrections preserve received money and require reasons where applicable.

The right pane shows named steps, actual calculated fees, minutes and times.
Show exact record changes opens every before/after record detail. Nothing is saved
before Confirm changes. A changed journal invalidates an old plan; replay is blocked.
Known generated receipt timestamps alone do not invalidate equivalent business
effects. Money, identity, state and allocation changes still fail effect checks.

## Context and bulk intake

Relevant profiles are retrieved across the directory before compaction, including
accent/contact matching and recent classes. Ambiguous names require a full name or
student #ID. A single-student result/approved action supplies session context for
follow-ups such as “her” or “the same student”. The ↺ button clears the conversation,
pending review and selected-person context without deleting academy data.
Per-day opening periods, closures, teacher absences and computed relative dates
are provided to planning; final conflict/hours checks still run in the preview.

Use Import a file / Paste a group for large Excel/CSV or pasted lists, inspect
column mappings, currency and row issues, then approve valid rows. Unsupported or
ambiguous files need review. Relabeling currency is not conversion. No vision
projection model or universal image/document recognition is included.

Built-in “How do I…” guidance returns actual workflows and a relevant page button
without generation. Free-form model requests show a working animation and can be
stopped. Direct routine queries do not load the language model.

## Adaptation and practical limits

The new model is adapted with local domain instructions, curated examples, record
retrieval, typed dependencies and deterministic literal checks. This is not weight
fine-tuning; no customer records were used to train weights. Eight synthetic model
checks and isolated integration tests do not establish general accuracy. The newer
model can be slower than the previous one; measurements and hardware scope are in
release-validation-v23.json. Human review remains essential.

This is an offline manager release, not a student portal, chat, connected banking
or concurrent multi-branch server. The installer is unsigned and verified on one
Windows workstation, not a device matrix. See AI_BUNDLE.md and VALIDATION.md.
