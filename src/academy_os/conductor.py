"""Evidence-based decisions. Deferral changes attention, never accounting."""

import hashlib
import json
from datetime import date, datetime, timedelta

from academy_os.agenda import clock, daily_brief
from academy_os.billing import Billing
from academy_os.business import Operations
from academy_os.lesson_followup import LessonFollowup
from academy_os.manager_finance import ManagerFinance

SCHEMA = (
    """CREATE TABLE IF NOT EXISTS decision_preferences(
       id INTEGER PRIMARY KEY,actor TEXT NOT NULL,task_key TEXT NOT NULL,
       fingerprint TEXT NOT NULL,mode TEXT NOT NULL CHECK(mode IN('pin','snooze','dismiss')),
       until_at TEXT NOT NULL DEFAULT '',reason TEXT NOT NULL DEFAULT '',updated TEXT NOT NULL,
       UNIQUE(actor,task_key))""",
)


def timeline_phase(lesson, now):
    if lesson["status"] == "cancelled":
        return "cancelled"
    if lesson.get("manager_state") == "completed":
        return "finished"
    if now < datetime.fromisoformat(lesson["starts"]):
        return "not_started"
    if now < datetime.fromisoformat(lesson["ends"]):
        return "in_progress"
    return (
        "conduct_overrun" if lesson.get("manager_state") == "started" else "awaiting_confirmation"
    )


def identity(item):
    return ":".join(
        str(item.get(k, "")) for k in ("key", "receipt_id", "invoice_id", "lesson_id", "student_id")
    )


def fingerprint(item):
    return hashlib.sha256(
        json.dumps(item, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode()
    ).hexdigest()


class Conductor:
    def __init__(self, repo):
        self.repo, self.db = repo, repo.db
        self.ops, self.finance = Operations(repo.db), ManagerFinance(repo.db)

    @property
    def actor(self):
        return self.db.connection.execute("SELECT current_actor()").fetchone()[0]

    def _raw(self, now):
        academy = self.repo.academy()
        day = now.date().isoformat()
        items, grouped = [], {}
        for item in daily_brief(self.db, academy, now, include_finance=False):
            key = item["key"]
            if key in {"not_started", "in_progress", "collect_invoice", "collect_balance"}:
                continue
            if key in {"attendance_needed", "lesson_review_needed", "longer_lesson"}:
                target = grouped.setdefault(
                    item["lesson_id"],
                    dict(item, key="conduct_review_class", category="classes", evidence=[]),
                )
                target["rank"] = min(target["rank"], item["rank"])
                target["evidence"].append(key)
            else:
                category = (
                    "money"
                    if key in {"generate_due", "package_low", "month_close"}
                    else "setup"
                    if key in {"missing_fee", "no_upcoming"}
                    else "classes"
                )
                items.append(dict(item, category=category, evidence=[key]))
        items.extend(grouped.values())
        for lesson in self.ops.lessons():
            if (
                lesson["status"] == "scheduled"
                and lesson["manager_state"] == "started"
                and lesson["ends"] <= now.isoformat()
                and lesson["id"] not in grouped
            ):
                items.append(
                    dict(
                        key="conduct_review_class",
                        rank=0,
                        category="classes",
                        name=lesson["student"],
                        student_id=lesson["student_id"],
                        lesson_id=lesson["id"],
                        when=lesson["starts"][:16].replace("T", " "),
                        evidence=["conduct_overrun"],
                    )
                )
        accounts = self.finance.accounts(academy.currency, as_of=day)
        due = {}
        for invoice in Billing(self.db).invoices(day):
            if invoice["currency"] == academy.currency and invoice["remaining"] > 0:
                due.setdefault(invoice["student_id"], []).append(invoice)
        available = self.ops.rows(
            "SELECT l.student_id,SUM(l.amount-COALESCE((SELECT SUM(amount) FROM allocations a "
            "WHERE a.payment_id=l.id),0)-COALESCE((SELECT SUM(amount) FROM lesson_payments p "
            "WHERE p.payment_id=l.id),0)) AS available FROM ledger l "
            "WHERE l.kind='payment' AND l.voided=0 AND l.currency=? AND l.occurred<=? "
            "GROUP BY l.student_id",
            (academy.currency, day),
        )
        credits = {r["student_id"]: r["available"] for r in available}
        unpaid_classes = {
            r["student_id"]
            for r in LessonFollowup(self.db).reviews()
            if r["remaining"] > 0 and r["currency"] == academy.currency
        }
        for account in accounts:
            sid = account["id"]
            overdue = [r for r in due.get(sid, []) if r["due"] <= day]
            if credits.get(sid, 0) > 0 and (due.get(sid) or sid in unpaid_classes):
                items.append(
                    dict(
                        key="conduct_allocate",
                        rank=1,
                        category="money",
                        name=account["name"],
                        student_id=sid,
                        amount=credits[sid],
                        currency=academy.currency,
                        evidence=["conduct_received_unallocated"],
                    )
                )
            if account["balance"] > 0:
                oldest = min((r["due"] for r in overdue), default="")
                items.append(
                    dict(
                        key="conduct_collect",
                        rank=2 if oldest else 4,
                        category="money",
                        name=account["name"],
                        student_id=sid,
                        amount=account["balance"],
                        currency=academy.currency,
                        when=oldest,
                        evidence=["conduct_net_evidence"],
                    )
                )
        trashed = {
            r["record_id"]
            for r in self.ops.rows("SELECT record_id FROM trash_items WHERE kind='students'")
        }
        for report in self.finance.reports():
            if report["status"] == "pending" and report["student_id"] not in trashed:
                items.append(
                    dict(
                        key="conduct_receipt",
                        rank=0,
                        category="money",
                        name=report["student"],
                        student_id=report["student_id"],
                        receipt_id=report["id"],
                        amount=report["amount"],
                        currency=report["currency"],
                        when=report["occurred"],
                        reference=report["reference"],
                        evidence=["conduct_pending_evidence"],
                    )
                )
        return items, accounts

    def snapshot(self, now=None, agenda_day=None):
        academy = self.repo.academy()
        now = now or clock(academy)
        if now.tzinfo:
            raise ValueError("date_invalid")
        day = agenda_day or now.date().isoformat()
        date.fromisoformat(day)
        raw, accounts = self._raw(now)
        preferences = {
            r["task_key"]: r
            for r in self.ops.rows(
                "SELECT * FROM decision_preferences WHERE actor=?", (self.actor,)
            )
        }
        items = []
        for raw_item in raw:
            item = dict(raw_item, task_key=identity(raw_item), fingerprint=fingerprint(raw_item))
            pref = preferences.get(item["task_key"])
            current = pref and pref["fingerprint"] == item["fingerprint"]
            item["pinned"] = bool(current and pref["mode"] == "pin")
            item["deferred"] = bool(
                current
                and (
                    pref["mode"] == "dismiss"
                    or pref["mode"] == "snooze"
                    and pref["until_at"] > now.isoformat()
                )
            )
            item["deferred_until"] = pref["until_at"] if item["deferred"] else ""
            item["reason_note"] = pref["reason"] if item["deferred"] else ""
            items.append(item)
        items.sort(
            key=lambda r: (not r["pinned"], r["rank"], r.get("when", ""), r["name"], r["task_key"])
        )
        lessons = self.ops.lessons(day)
        for lesson in lessons:
            lesson["phase"] = timeline_phase(lesson, now)
        return dict(
            day=day,
            now=now.isoformat(),
            items=items,
            lessons=lessons,
            collect=sum(max(0, r["balance"]) for r in accounts),
            credit=sum(max(0, -r["balance"]) for r in accounts),
            pending=sum(i["key"] == "conduct_receipt" for i in raw),
            actionable=sum(not i["deferred"] for i in items),
            review=sum(i["key"] == "conduct_review_class" for i in items),
        )

    def attention(self, item, mode, now=None, minutes=60, reason=""):
        now = now or clock(self.repo.academy())
        if now.tzinfo or mode not in {"pin", "snooze", "dismiss", "reset"}:
            raise ValueError("action_invalid")
        if mode == "snooze" and (type(minutes) is not int or not 1 <= minutes <= 10080):
            raise ValueError("terms_invalid")
        if mode == "dismiss" and not reason.strip():
            raise ValueError("reason_required")
        if len(reason) > 500:
            raise ValueError("terms_invalid")
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            raw, _ = self._raw(now)
            fresh = next((r for r in raw if identity(r) == item["task_key"]), None)
            if not fresh or fingerprint(fresh) != item["fingerprint"]:
                raise ValueError("plan_stale")
            if mode == "reset":
                self.db.connection.execute(
                    "DELETE FROM decision_preferences WHERE actor=? AND task_key=?",
                    (self.actor, item["task_key"]),
                )
                return
            until = (now + timedelta(minutes=minutes)).isoformat() if mode == "snooze" else ""
            self.db.connection.execute(
                "INSERT INTO decision_preferences(actor,task_key,fingerprint,mode,until_at,reason,"
                "updated) VALUES(?,?,?,?,?,?,?) ON CONFLICT(actor,task_key) DO UPDATE SET "
                "fingerprint=excluded.fingerprint,mode=excluded.mode,until_at=excluded.until_at,"
                "reason=excluded.reason,updated=excluded.updated",
                (
                    self.actor,
                    item["task_key"],
                    item["fingerprint"],
                    mode,
                    until,
                    reason.strip(),
                    now.isoformat(),
                ),
            )
