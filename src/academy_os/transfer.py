"""Bounded tabular imports and an explicit, portable financial exchange contract."""

import copy
import csv
import hashlib
import io
import json
import re
import uuid
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from zipfile import ZipFile

from babel.numbers import get_currency_precision

from academy_os.business import Operations, minor_amount
from academy_os.transactions import JoinedDatabase

PAYMENT_METHODS = ("cash", "card", "bank_transfer", "cheque", "direct_debit", "online", "other")
ALIASES = {
    "name": (
        "name,full name,fullname,student,student name,student full name,nom complet,"
        "nom et prénom,élève,نام,نام کامل,هنرجو,نام هنرجو,نام دانش آموز,نام دانش‌آموز,"
        "نام و نام خانوادگی,اسم و فامیل"
    ),
    "first_name": "first name,firstname,given name,prénom,prenom,اسم",
    "last_name": "last name,lastname,surname,family name,nom de famille,nom,فامیل,نام خانوادگی",
    "phone": "phone,telephone,téléphone,mobile,شماره,شماره تماس,تلفن,موبایل",
    "email": "email,e-mail,courriel,ایمیل",
    "address": "address,adresse,آدرس,ادرس",
    "birthday": "birthday,birth date,date of birth,date de naissance,تاریخ تولد",
    "instrument": "instrument,ساز",
    "level": "level,niveau,سطح",
    "guardian": "guardian,parent,responsable,سرپرست",
    "notes": "notes,note,description,توضیحات",
    "amount": "amount,paid,paid amount,payment amount,montant,مبلغ,پرداخت,مبلغ واریزی",
    "currency": "currency,devise,ارز",
    "date": "date,payment date,occurred,date de paiement,تاریخ,تاریخ پرداخت,روز",
    "method": "method,payment method,type de paiement,روش پرداخت,نوع پرداخت,نوع واریزی",
    "reference": "reference,transaction id,référence,شماره پیگیری,شناسه تراکنش",
    "purchased_sessions": (
        "sessions,session count,number of sessions,séances,nb séances,تعداد جلسه,تعداد جلسات"
    ),
    "duration_minutes": "duration,duration minutes,minutes,durée,مدت جلسه,مدت",
    "lesson_fee": "lesson fee,session fee,price per session,tarif,قیمت جلسه,شهریه جلسه",
}


def normalized(value):
    return re.sub(r"[\s_\-]+", " ", str(value).strip().lower()).replace("ي", "ی").replace("ك", "ک")


def number(value):
    return (
        str(value).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")).strip()
    )


def payment_number(value):
    value = (
        number(value).replace("٬", "").replace("٫", ".").replace("\u202f", "").replace("\u00a0", "")
    )
    if re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", value):
        return value.replace(",", "")
    if re.fullmatch(r"\d+,\d{1,2}", value):
        return value.replace(",", ".")
    return value


def parse_date(value):
    value = number(value)
    if len(value) > 10:
        try:
            value = datetime.fromisoformat(value).date().isoformat()
        except ValueError as exc:
            raise ValueError("import_date_invalid") from exc
    for pattern in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            parsed = datetime.strptime(value, pattern).date()
            # Jalali dates require an explicit conversion rather than a silent Gregorian guess.
            if not 1900 <= parsed.year <= 2200:
                break
            return parsed.isoformat()
        except ValueError:
            pass
    raise ValueError("import_date_invalid")


def read_rows(path, sheet_name=None):
    path = Path(path)
    suffix = path.suffix.lower() or (path.name.lower() if path.name.startswith(".") else "")
    if not 0 < path.stat().st_size <= 8_000_000:
        raise ValueError("import_invalid")
    if suffix == ".xlsx":
        # Reject compressed bombs before openpyxl reads shared strings/styles.
        with ZipFile(path) as archive:
            if (
                len(archive.infolist()) > 2000
                or sum(i.file_size for i in archive.infolist()) > 32_000_000
            ):
                raise ValueError("import_invalid")
            for info in archive.infolist():
                if info.filename.endswith(".xml"):
                    xml = archive.read(info.filename)
                    if b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
                        raise ValueError("import_invalid")
        from openpyxl import load_workbook

        workbook = load_workbook(
            io.BytesIO(path.read_bytes()), read_only=True, data_only=False, keep_links=False
        )
        try:
            sheet = workbook[sheet_name] if sheet_name else workbook.active
            if (sheet.max_column or 0) > 60 or (sheet.max_row or 0) > 5001:
                raise ValueError("import_invalid")
            if sheet.max_column is None or sheet.max_row is None:
                sheet.reset_dimensions()
            values = []
            for row in sheet.iter_rows():
                if len(values) >= 5001 or len(row) > 60:
                    raise ValueError("import_invalid")
                if any(c.data_type == "f" for c in row):
                    raise ValueError("import_formula")
                values.append(
                    [
                        c.value.isoformat()
                        if isinstance(c.value, (date, datetime))
                        else ""
                        if c.value is None
                        else str(c.value)
                        for c in row
                    ]
                )
        finally:
            workbook.close()
        if not values:
            raise ValueError("import_invalid")
        headers, rows = detect_header(values)
    elif suffix == ".json":
        values = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(values, dict):
            candidates = [
                values[key]
                for key in ("students", "records", "data")
                if isinstance(values.get(key), list)
            ]
            if len(candidates) == 1:
                values = candidates[0]
        if (
            not isinstance(values, list)
            or not values
            or not all(isinstance(v, dict) for v in values)
        ):
            raise ValueError("import_invalid")
        headers = list(dict.fromkeys(k for row in values for k in row))
        if any(
            not isinstance(v, (str, int, float, type(None))) for row in values for v in row.values()
        ):
            raise ValueError("import_invalid")
        rows = [[str(row.get(k, "") or "") for k in headers] for row in values]
    elif suffix in (".csv", ".tsv", ".txt"):
        raw = path.read_bytes()
        try:
            content = raw.decode(
                "utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
            )
        except UnicodeDecodeError:
            # Legacy Excel ANSI tables; mapping is always visible for review.
            candidates = [raw.decode(encoding) for encoding in ("cp1252", "cp1256")]
            content = max(
                candidates,
                key=lambda value: sum(
                    alias in normalized(value[:8192])
                    for group in ALIASES.values()
                    for alias in group.split(",")
                ),
            )
        separator = re.match(r"^sep=([,;\t|])\r?\n", content, re.I)
        if separator:
            delimiter = separator[1]
            content = content[separator.end() :]
            dialect = type("ExcelExport", (csv.excel,), {"delimiter": delimiter})
        else:
            try:
                dialect = csv.Sniffer().sniff(content[:8192], delimiters=",;\t|")
            except csv.Error:
                dialect = csv.excel_tab if suffix == ".tsv" else csv.excel
        headers, rows = detect_header(list(csv.reader(io.StringIO(content), dialect)))
    else:
        raise ValueError("import_format")
    headers = [str(h).strip() for h in headers]
    rows = [r for r in rows if any(str(v).strip() for v in r)]
    if (
        not headers
        or len(headers) > 60
        or len(set(headers)) != len(headers)
        or not 1 <= len(rows) <= 5000
        or any(len(r) != len(headers) for r in rows)
    ):
        raise ValueError("import_invalid")
    return headers, rows


def guess_columns(headers):
    aliases = {
        normalized(alias): key
        for key, values in ALIASES.items()
        for alias in [key, *values.split(",")]
    }
    result = {}
    used = set()
    for i, header in enumerate(headers):
        value = normalized(re.sub(r"[\[\(].*?[\]\)]", "", str(header)))
        key = aliases.get(value)
        if not key:
            matches = {
                k
                for alias, k in aliases.items()
                if len(alias) >= 4
                and re.fullmatch(r"(?:student |élève |هنرجو )?" + re.escape(alias), value)
            }
            if len(matches) == 1:
                key = matches.pop()
        if key and key not in used:
            result[i] = key
            used.add(key)
    return result


def detect_header(values):
    values = [list(row) for row in values if any(str(v).strip() for v in row)]
    if not values:
        raise ValueError("import_invalid")
    # Skip titles/blank rows above an explicitly recognizable table header.
    for index, row in enumerate(values[:20]):
        mapping = guess_columns(row)
        if (
            "name" in mapping.values()
            or "first_name" in mapping.values()
            or {"date", "amount"} <= set(mapping.values())
        ):
            width = len(row)
            headers = [str(v).strip() or ("Column " + str(i + 1)) for i, v in enumerate(row)]
            rows = values[index + 1 :]
            return headers, [r + [""] * (width - len(r)) if len(r) < width else r for r in rows]
    headers, *rows = values
    return headers, rows


def read_paste(content):
    if not content.strip() or len(content) > 200000:
        raise ValueError("import_invalid")
    lines = [line.strip() for line in content.splitlines() if line.strip()]
    if any("\t" in line or "|" in line or ";" in line or "," in line for line in lines):
        try:
            dialect = csv.Sniffer().sniff(content[:8192], delimiters=",;\t|")
            values = list(csv.reader(io.StringIO(content), dialect))
        except csv.Error as exc:
            raise ValueError("import_invalid") from exc
        mapping = guess_columns(values[0])
        if mapping:
            return detect_header(values)
        width = len(values[0])
        if any(len(row) != width for row in values):
            raise ValueError("import_invalid")
        # Never infer unidentified financial columns from their cell values.
        return ["name", *["Column " + str(i + 1) for i in range(1, width)]], values
    names = [re.sub(r"^\s*(?:[-•]|[۰-۹0-9]+[.)])\s*", "", line) for line in lines]
    if len(names) > 5000:
        raise ValueError("import_invalid")
    return ["name"], [[name] for name in names]


def workbook_sheets(path):
    if (Path(path).suffix.lower() or Path(path).name.lower()) != ".xlsx":
        return []
    # read_rows performs full size/XML validation before workbook parsing.
    read_rows(path)
    from openpyxl import load_workbook

    book = load_workbook(
        io.BytesIO(Path(path).read_bytes()), read_only=True, data_only=False, keep_links=False
    )
    try:
        return book.sheetnames
    finally:
        book.close()


class SmartImport:
    """Dry-run in a rollback transaction; confirmation is bound to actor and DB revision."""

    def __init__(self, repository):
        self.repo = repository
        self.pending = {}

    def revision(self):
        return self.repo.db.connection.execute(
            "SELECT COALESCE(MAX(id),0) FROM audit_events"
        ).fetchone()[0]

    def one(self, ops, people, row, index):
        self.problem_row = index
        name = " ".join(
            filter(None, [row.get("first_name", ""), row.get("last_name", "")])
        ) or row.get("name", "")
        if row.get("last_name") and not row.get("first_name") and row.get("name"):
            name = row["name"] + " " + row["last_name"]
        if not name.strip():
            raise ValueError("person_name_required")
        matches = people.get(normalized(name), [])
        if len(matches) > 1 or (matches and not matches[0]["active"]):
            raise ValueError("import_duplicate")
        values = {
            k: row[k]
            for k in ("instrument", "level", "phone", "email", "guardian", "address", "notes")
            if row.get(k)
        }
        if row.get("birthday"):
            values["birthday"] = parse_date(row["birthday"])
        for key in ("purchased_sessions", "duration_minutes"):
            if row.get(key):
                values[key] = int(number(row[key]))
        currency = row.get("currency", "").upper() or self.repo.academy().currency
        if row.get("lesson_fee"):
            values["lesson_fee"] = minor_amount(payment_number(row["lesson_fee"]), currency)
            values["fee_currency"] = currency
            if currency != self.repo.academy().currency:
                raise ValueError("import_currency")
        if matches:
            student = matches[0]
            # Existing profile data is never silently overwritten by a bank/payment row.
            for key, value in values.items():
                if student.get(key) not in ("", None, 0, value):
                    raise ValueError("import_profile_conflict")
            identity = student["id"]
            if values:
                updated = dict(student)
                updated.pop("id")
                updated.update(values)
                ops.save_entity("students", updated, identity)
        else:
            identity = ops.save_entity("students", dict(name=name, **values))
            student = ops.entity("students", identity)
            people[normalized(name)] = [student]
        amount = None
        if row.get("amount"):
            if not row.get("date"):
                raise ValueError("import_date_invalid")
            occurred = parse_date(row["date"])
            amount = minor_amount(payment_number(row["amount"]), currency)
            reference = row.get("reference", "")
            signature = (identity, amount, currency, occurred, row.get("method", ""), reference)
            duplicate = ops.rows(
                "SELECT id FROM ledger WHERE student_id=? AND kind='payment' AND amount=? "
                "AND currency=? AND occurred=? AND method=? AND reference=? AND voided=0",
                signature,
            )
            if duplicate:
                raise ValueError("import_payment_duplicate")
            ops.add_transaction(
                identity,
                "payment",
                amount,
                currency,
                occurred,
                row.get("method", ""),
                reference,
                row.get("notes", ""),
            )
        return dict(
            row=index,
            name=name,
            student_id=identity,
            action="existing" if matches else "new",
            amount=amount,
            currency=currency,
            date=row.get("date", ""),
            method=row.get("method", ""),
            sessions=values.get("purchased_sessions", ""),
        )

    def execute(self, rows):
        ops = Operations(JoinedDatabase(self.repo.db))
        people = {}
        for student in ops.entities("students", include_archived=True):
            people.setdefault(normalized(student["name"]), []).append(student)
        results = [self.one(ops, people, row, index) for index, row in enumerate(rows, 2)]
        self.problem_row = None
        return results

    def inspect(self, headers, data, mapping):
        if len(set(mapping.values())) != len(mapping) or not set(mapping.values()) <= set(ALIASES):
            raise ValueError("import_invalid")
        rows = [{key: str(row[column]).strip() for column, key in mapping.items()} for row in data]
        connection = self.repo.db.connection
        connection.execute("BEGIN IMMEDIATE")
        revision = self.revision()
        ops = Operations(JoinedDatabase(self.repo.db))
        people = {}
        for student in ops.entities("students", include_archived=True):
            people.setdefault(normalized(student["name"]), []).append(student)
        valid, results, issues = [], [], []
        try:
            for number, row in enumerate(rows, 2):
                connection.execute("SAVEPOINT intake_row")
                try:
                    result = self.one(ops, people, row, len(valid) + 2)
                except ValueError as exc:
                    connection.execute("ROLLBACK TO intake_row")
                    issues.append(
                        dict(
                            row=number,
                            name=row.get("name")
                            or " ".join([row.get("first_name", ""), row.get("last_name", "")]),
                            code=str(exc),
                        )
                    )
                    people = {}
                    for student in ops.entities("students", include_archived=True):
                        people.setdefault(normalized(student["name"]), []).append(student)
                else:
                    valid.append(row)
                    results.append(result)
                finally:
                    connection.execute("RELEASE intake_row")
        finally:
            connection.rollback()
            self.problem_row = None
        token = str(uuid.uuid4()) if valid else None
        if token:
            self.pending[token] = (copy.deepcopy(valid), results, revision, self.repo.db.actor)
        return token, results, issues

    def preview(self, headers, data, mapping):
        if len(set(mapping.values())) != len(mapping) or not set(mapping.values()) <= set(ALIASES):
            raise ValueError("import_invalid")
        rows = [{key: str(row[column]).strip() for column, key in mapping.items()} for row in data]
        connection = self.repo.db.connection
        connection.execute("BEGIN IMMEDIATE")
        revision = self.revision()
        try:
            results = self.execute(rows)
        finally:
            connection.rollback()
        token = str(uuid.uuid4())
        self.pending[token] = (copy.deepcopy(rows), results, revision, self.repo.db.actor)
        return token, results

    def apply(self, token):
        if token not in self.pending:
            raise ValueError("plan_stale")
        rows, expected, revision, actor = self.pending[token]
        with self.repo.db.connection:
            self.repo.db.connection.execute("BEGIN IMMEDIATE")
            if actor != self.repo.db.actor or revision != self.revision():
                raise ValueError("plan_stale")
            actual = self.execute(rows)
            if actual != expected:
                raise ValueError("plan_stale")
            self.repo.db.connection.execute(
                "INSERT INTO assistant_runs(id,plan_json,event_start,event_end) VALUES(?,?,?,?)",
                (
                    token,
                    json.dumps([dict(source="student_intake", rows=len(actual))]),
                    revision + 1,
                    self.revision(),
                ),
            )
        del self.pending[token]
        return actual


def export_finance(repository, path):
    """Documented Academy Finance v2 interchange; MoneyGuard adapter pending consumer schema."""
    entries = Operations(repository.db).ledger()
    currency_scale = {r["currency"]: get_currency_precision(r["currency"]) for r in entries}
    rows = [
        dict(
            transaction_id=r["id"],
            student_id=r["student_id"],
            student=r["student"],
            date=r["occurred"],
            kind=r["kind"],
            amount_minor=r["amount"],
            amount=format(Decimal(r["amount"]).scaleb(-currency_scale[r["currency"]]), "f"),
            currency=r["currency"],
            method=r["method"],
            reference=r["reference"],
            voided=r["voided"],
            note=r["note"],
        )
        for r in entries
    ]
    payload = dict(
        format="academy-finance-exchange",
        version=2,
        academy_id=repository.setting("academy_id", ""),
        academy=repository.academy().name,
        amount_encoding="integer_minor_units",
        currencies=currency_scale,
        transactions=rows,
    )
    csv_file = io.StringIO(newline="")
    writer = csv.DictWriter(
        csv_file,
        fieldnames=list(rows[0])
        if rows
        else [
            "transaction_id",
            "student_id",
            "student",
            "date",
            "kind",
            "amount_minor",
            "amount",
            "currency",
            "method",
            "reference",
            "voided",
            "note",
        ],
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(
            {
                k: "'" + str(v) if isinstance(v, str) and v.startswith(("=", "+", "-", "@")) else v
                for k, v in row.items()
            }
        )
    files = {
        "finance.json": json.dumps(payload, ensure_ascii=False, indent=2).encode(),
        "transactions.csv": csv_file.getvalue().encode("utf-8-sig"),
    }
    with ZipFile(path, "w") as archive:
        for key, content in files.items():
            archive.writestr(key, content)
        archive.writestr(
            "manifest.json",
            json.dumps(
                {
                    "format": payload["format"],
                    "version": 2,
                    "sha256": {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
                },
                indent=2,
            ),
        )
    return payload


def reconcile(repository, rows):
    payments = [
        r for r in Operations(repository.db).ledger() if r["kind"] == "payment" and not r["voided"]
    ]
    used = set()
    results = []
    for row in rows:
        amount = minor_amount(
            number(row["amount"]), row.get("currency") or repository.academy().currency
        )
        occurred = parse_date(row["date"])
        currency = row.get("currency") or repository.academy().currency
        reference = row.get("reference", "").strip()
        candidates = [
            r
            for r in payments
            if r["currency"] == currency
            and r["amount"] == amount
            and r["occurred"] == occurred
            and (not reference or r["reference"] == reference)
        ]
        state = (
            "matched"
            if len(candidates) == 1 and candidates[0]["id"] not in used
            else "ambiguous"
            if candidates
            else "unmatched"
        )
        if state == "matched":
            used.add(candidates[0]["id"])
        results.append(
            dict(
                date=occurred,
                amount_minor=amount,
                currency=currency,
                reference=reference,
                state=state,
                transaction_id=candidates[0]["id"] if state == "matched" else None,
            )
        )
    return dict(
        bank_rows=results, missing_from_bank=[r["id"] for r in payments if r["id"] not in used]
    )
