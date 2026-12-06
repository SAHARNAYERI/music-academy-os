# Financial interchange v1 and MoneyGuard

No MoneyGuard input specification was supplied. This is a documented neutral format
intended for an adapter/importer. Direct compatibility with a MoneyGuard product has
not been verified. The app neither sends data nor opens an online financial account.

The ZIP contains:

- finance.json: UTF-8 JSON, `format=academy-os-finance`, `version=1`.
- transactions.csv: UTF-8 with BOM, original transaction fields and integer minor units.
- summary.csv: UTF-8 with BOM, one row per original currency.
- manifest.json: SHA-256 of each other file’s exact bytes.

JSON metadata: UTC generation time; academy name/country/timezone; inclusive period
start/end; currency decimal precision; integer-minor-unit amount encoding. Transaction
scope is all records through period end, allowing opening balances to be reconstructed.
Summary `charged`/`received` flows cover the selected period only. `outstanding` sums
positive per-student balances through period end; `credit` sums absolute negative
balances. Do not sum different currencies or interpret billed tuition as cash received.

Transactions preserve IDs, student IDs/names, charge/payment kind, positive integer
amount, original currency, local academy date, method/reference/note, void flag/reason.
Use (source academy workspace, transaction ID) to avoid duplicate imports. Workspace
identity mapping is the importing adapter’s responsibility; filenames are not identities.
Invoices include IDs, enrollment/student/charge references, period/due, original amount,
currency, paid/remaining and current charge-void flag. Allocations reference included
invoices and payment ledger IDs, with amount/date/current payment-void flag. Voided
records remain in the export; exclude them from live financial totals. Records dated
beyond period end are excluded. No exchange-rate conversion or tax mapping is inferred.

`findings` are rule-based prompts: overdue invoice, voided transaction and payment not
linked to an included invoice. They are not fraud findings or statutory accounting.
Reports apply current record state to the selected dates; changing a past record or
voiding it later changes a re-export. No immutable historical closing snapshot exists yet.

For spreadsheet safety, text CSV cells beginning with =, +, -, @ (after whitespace)
receive a leading apostrophe. JSON retains the exact original strings for importers.
Money is never exported as a floating-point number. Checksums detect accidental changes;
they are not digital signatures, encryption or a guarantee against deliberate tampering.

The included sample-phase56-finance.zip uses fictional demo transactions. Transfer of
personal data, encryption-at-rest, external credentials and automatic MoneyGuard posting
are outside this deliverable. An adapter should validate manifest, version, references,
minor-unit precision and void semantics before importing.
