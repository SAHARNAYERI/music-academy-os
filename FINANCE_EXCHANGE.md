# Academy Finance Exchange v2

Data Hub → Finance export creates a ZIP containing `finance.json`,
`transactions.csv` and a SHA-256 manifest. This is a documented interchange
contract for a MoneyGuard adapter, not a claim that an unknown MoneyGuard
importer already accepts it. Its consumer schema must be provided to build and
test that adapter.

Each transaction has `transaction_id`, `student_id`, `student`, `date` (Gregorian
YYYY-MM-DD), `kind` (`payment` or `charge`), `amount_minor` (positive integer),
`amount` (decimal major-unit string), `currency` (ISO 4217), `method`, `reference`,
`voided` (0/1) and `note`. A payment is incoming money; a charge is tuition owed,
not bank income. Exclude voided rows when computing live totals. Refunds and
expenses are not represented as incoming payments.

The JSON root contains format `academy-finance-exchange`, version 2, academy
identity, currency precision and all ledger records, including voided history.
IDs are stable within the academy workspace. CSV is UTF-8 with BOM. Text beginning
with spreadsheet formula markers is prefixed with an apostrophe in CSV; the JSON
keeps original text. Amounts in JSON remain integers; there is no floating-point
rounding or currency conversion.

Bank review accepts incoming-payment tables with date and positive amount;
currency defaults to the academy currency. Reference is optional. It compares
exact date, amount, currency and reference when present, uses each ledger payment
at most once, and flags ambiguous/repeated matches. It is read-only and may
export its report as JSON. Missing references, settlement delays, fees, partial
settlements, refunds or multiple payments of the same amount require human review.
An absent ledger payment is relative to the uploaded file's coverage, not proof
that the bank omitted it. This does not certify the statement's authenticity.

Student imports accept XLSX, UTF-8/UTF-16 CSV/TSV/TXT tables and JSON arrays of
objects. Files are limited to 8 MB, 60 columns and 5,000 data rows. XLSX uses its
active sheet; formulas must first be exported as values. Raw XLS, PDFs, images,
encrypted workbooks and arbitrary documents are not silently guessed. Convert
them to a supported table first. Supported dates are Gregorian YYYY-MM-DD,
YYYY/MM/DD, DD/MM/YYYY or DD.MM.YYYY; other calendars require conversion.
Headers in English, French and Persian are mapped with a visible correction step.
Payment amounts are major currency units, must be positive, and require a date.
Existing students are reused by unique full name. Ambiguous identities, conflicting
profile values and apparent duplicate payments are rejected for correction.
The whole import is previewed with rollback and applied atomically after review.
