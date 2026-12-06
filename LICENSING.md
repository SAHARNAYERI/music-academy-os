# Release licensing and publisher kit

Frozen customer release: full-feature 30-day trial from first real workspace start;
then view/export/backup only until a valid academy-bound license is activated.
Demo remains separate and clearly fictional. Source runs are development mode.
Starter/Studio/Signature are currently labels with equal entitlements. No checkout,
price, automatic renewal or remote activation service is claimed.

Only the public Ed25519 verification key is shipped to customers. PublisherKit
contains PublisherDesk.exe and the protected private key; keep this whole kit
private. The initial key is Windows-DPAPI protected and works under the Windows
account on which this release was built. Immediately export an encrypted PEM
backup from PublisherDesk, choose a strong password, and store the backup and
password separately. Import that backup to move the publisher desk to another PC.
The customer installers/source ZIP do not include private keys.

Copy Academy UUID from the customer's License page, enter it in PublisherDesk,
choose the plan and inclusive YYYY-MM-DD dates, and save an .academylicense file.
The customer imports it from License. Signature, academy binding and inclusive
start/end dates are verified. Replacing the signing key requires rebuilding the
client; restoring a different academy backup restores its academy ID and license.
The publisher CLI is also retained in tools/license_admin.py for developers.

Trial start/latest dates use Windows DPAPI and a file beside the live database,
not inside ordinary academy backups. Restoring a normal backup does not reset
the trial. A backwards date or damaged protected state pauses unlicensed writes;
correct the PC date or activate a valid signed license. Protected state is bound
to the Windows user. A local administrator can reset files or alter the program;
this is offline entitlement enforcement, not tamper-proof DRM. Signed licenses
also rely on the local academy calendar; an administrator can change that clock.
Data remains available after expiry. No client key material enables issuing licenses.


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


## Release 1.10.0 activation envelopes

The priced membership screen quotes USD 35 per month for 1, 3, 6 or 12 months.
HARMONY coupons reduce the quote but do not themselves mint an entitlement. A
provider-issued `.academylicense` can also be encoded as `ACADEMY1.` followed by
unpadded URL-safe Base64 of its JSON envelope. The application verifies the original
Ed25519 signature, academy identity and dates before activation; encoding adds no
authority. Paste this signed envelope in the existing code field and Apply code, or
use the dedicated activation-code button. Reapplying the same envelope preserves
its expiry and cannot renew it. No publisher signing key or gift ledger is bundled.
Offline global coupon redemption still depends on one authoritative publisher ledger.
