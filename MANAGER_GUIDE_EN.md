# Music Academy OS 1.11.0 - Manager workflows

This release focuses on the manager: lessons, amounts due, reviewed receipts and settlement.
It does not add a student portal, a live payment gateway or automatic bank verification.

## Independent weekday hours

Open Academy settings > Hours > Hours for each weekday.
Set each day separately, e.g. Saturday 09:00-14:00. Add a second opening period for a midday break.
Uncheck Open for closed days. Special dates sets an override or closure for an individual date.
Save the day dialog, then save Academy settings. Use general hours removes weekly overrides,
while special dates remain. Each day supports two non-overlapping periods, with up to 366 date overrides.
Recurring lessons, slots, moves and new lessons respect configured periods. Existing lessons remain;
daily suggestions flag sessions outside changed hours rather than deleting them.

## Manager desk

Outstanding balances shows recorded charges minus confirmed receipts in the academy currency.
Account credit is a negative net balance. Pending confirmation is separate and does not reduce debt.
Other-currency entries remain in Finance. Name links open the student's financial workspace.
Receive & confirm payments is also available from Finance and student profiles.
A timetable alone does not create debt: explicitly record class outcomes, package charges or invoices.

## Receive and confirm payments

1. Record a payment to review. Enter student, reported amount, date, method, reference and note.
2. Pending reports are editable but do not yet create receipts or settle accounts.
3. Select a report and Confirm received money. Inspect the real bank/payment evidence yourself.
4. Review allocations to the oldest unpaid invoices and reviewed classes. Check that the money was received.
5. Confirm. One real receipt is created; confirming that same report again never duplicates it.

One receipt can cover multiple classes and invoices. Smaller amounts partially settle targets.
Any surplus stays unallocated. Unallocated receipt value differs from net account credit when unrelated
legacy charges remain. Disable automatic allocation to record money without target links.
Reject report requires a reason and does not change the ledger.

## Existing receipts and corrections

Select a student and Allocate an existing receipt. Pick available confirmed money, review and save.
No second receipt is created. Correct/void received money from Finance with a reason.
Voiding a receipt reopens associated balances while keeping history. No automatic bank refund occurs.
The original Add payment and amount-bearing file import remain manager-reviewed direct receipts;
use Pending reports for amounts not yet verified.

## Upgrade and limits

Close the app and take a backup before upgrading. Schema 13 preserves previous records and creates
a safety snapshot; older versions must not open upgraded data. Viewer/expired workspaces cannot confirm money.
This is manager confirmation, not a banking connection. Existing imports, bank matching, exports, billing,
attendance and backups remain. Validation covers one Windows machine, not every device or multi-branch network operation.
