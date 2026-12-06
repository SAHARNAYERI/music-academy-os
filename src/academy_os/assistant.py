"""Allowlisted academy actions: preview, stale-state protection and atomic application."""

import copy
import inspect
import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from academy_os.billing import Billing
from academy_os.business import Operations, minor_amount
from academy_os.equipment import Equipment
from academy_os.journey import Journey, integer, valid_date
from academy_os.models import Theme
from academy_os.scheduling import Scheduling
from academy_os.storage import Repository
from academy_os.transactions import JoinedDatabase

SCHEMA = (
    """CREATE TABLE assistant_runs(id TEXT PRIMARY KEY, created TEXT NOT NULL
        DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')), plan_json TEXT NOT NULL,
        event_start INTEGER NOT NULL,event_end INTEGER NOT NULL)""",
)


@dataclass(frozen=True)
class Preview:
    token: str
    fingerprint: int
    actions: tuple
    changes: tuple
    results: tuple
    writing: bool
    actor: str = "system"
    effective_at: str = ""


class ActionEngine:
    def __init__(self, repository, pages=()):
        self.repo = repository
        self.pages = tuple(pages)
        self.pending = {}

    def revision(self):
        return self.repo.db.connection.execute(
            "SELECT COALESCE(MAX(id),0) FROM audit_events"
        ).fetchone()[0]

    def registry(self, repository):
        ops = Operations(repository.db)
        journey = Journey(repository.db)
        billing = Billing(repository.db)
        equipment = Equipment(repository.db)
        scheduling = Scheduling(repository.db, repository.academy())
        from academy_os import workflow
        from academy_os.agenda import WeeklyTimetable, clock, live_state, move_from_calendar

        weekly = WeeklyTimetable(repository.db, repository.academy())

        def schedule_class(
            student_id, teacher_id, starts, minutes, room_id=None, instrument="", notes=""
        ):
            from academy_os.copilot_workflows import schedule_duration

            return schedule_duration(
                repository, student_id, teacher_id, starts, minutes, room_id, instrument, notes
            )

        def finish_class(
            lesson_id,
            actual_minutes,
            attendance_state="present",
            bill=None,
            overtime=True,
            reason="",
        ):
            from academy_os.copilot_workflows import finish_class as finish

            return finish(
                repository,
                lesson_id,
                actual_minutes,
                attendance_state,
                bill,
                overtime,
                reason,
                getattr(self, "_effective_at", None),
            )

        def report_receipt(
            student_id, amount, occurred, method="bank_transfer", reference="", note=""
        ):
            from academy_os.copilot_workflows import report_receipt as report

            return report(repository, student_id, amount, occurred, method, reference, note)

        def confirm_receipt(report_id, allocate=True):
            from academy_os.manager_finance import ManagerFinance

            if type(allocate) is not bool:
                raise ValueError("action_invalid")
            return ManagerFinance(repository.db).confirm(report_id, allocate)

        def reject_receipt(report_id, reason):
            from academy_os.manager_finance import ManagerFinance

            return ManagerFinance(repository.db).reject(report_id, reason)

        def manager_query(kind, student_id=None, from_date="", through="", minimum="0", limit=50):
            from academy_os.copilot_workflows import manager_query as query

            return query(repository, kind, student_id, from_date, through, minimum, limit)

        def app_help(topic="assistant"):
            from academy_os.copilot_help import app_help as help_for

            return help_for(topic, repository.language())

        def create_weekly_rule(
            student_id,
            teacher_id,
            starts,
            minutes,
            room_id=None,
            instrument="",
            notes="",
            until_date="",
        ):
            integer(minutes, 5, 480)
            first = datetime.fromisoformat(starts)
            from datetime import timedelta

            return weekly.save_rule(
                dict(
                    student_id=student_id,
                    teacher_id=teacher_id,
                    starts=starts,
                    ends=(first + timedelta(minutes=minutes)).isoformat(),
                    room_id=room_id,
                    instrument=instrument,
                    notes=notes,
                    until_date=until_date,
                )
            )

        def pause_weekly_rule(rule_id, reason):
            if not reason.strip():
                raise ValueError("reason_required")
            weekly.pause(rule_id)
            repository.db.connection.execute(
                "UPDATE weekly_rules SET notes=notes||? WHERE id=?", ("\n" + reason, rule_id)
            )

        def makeup_lesson(lesson_id, starts, ends):
            row = next((r for r in ops.lessons() if r["id"] == lesson_id), None)
            if row is None:
                raise ValueError("record_missing")
            return weekly.makeup(lesson_id, dict(row, starts=starts, ends=ends))

        def create_entity(kind, name, **values):
            return ops.save_entity(kind, dict(name=name, **values))

        def create_student(
            name,
            instrument="",
            level="",
            phone="",
            email="",
            guardian="",
            notes="",
            teacher_id=None,
            birthday="",
            address="",
            duration_minutes=60,
            lesson_fee="",
            fee_currency="",
            purchased_sessions=0,
        ):
            if not isinstance(lesson_fee, str):
                raise ValueError("action_invalid")
            return create_entity(
                "students",
                name,
                instrument=instrument,
                level=level,
                phone=phone,
                email=email,
                guardian=guardian,
                notes=notes,
                teacher_id=teacher_id,
                birthday=birthday,
                address=address,
                duration_minutes=duration_minutes,
                lesson_fee=minor_amount(lesson_fee, fee_currency or repository.academy().currency)
                if lesson_fee.strip() not in ("", "0", "0.0")
                else 0,
                fee_currency=fee_currency or repository.academy().currency,
                purchased_sessions=purchased_sessions,
            )

        def create_teacher(name, instrument="", phone="", email="", notes=""):
            return create_entity(
                "teachers", name, instrument=instrument, phone=phone, email=email, notes=notes
            )

        def register_students(students):
            from academy_os.copilot_intelligence import register_students as register

            return register(repository, create_student, students)

        def student_insight(student_id):
            from academy_os.copilot_intelligence import student_insight as insight

            return insight(repository, student_id)

        def create_room(name, capacity=1, notes=""):
            return create_entity("rooms", name, capacity=capacity, notes=notes)

        def edit_entity(kind, record_id, values):
            if kind not in ("students", "teachers", "rooms") or not isinstance(values, dict):
                raise ValueError("action_invalid")
            values = copy.deepcopy(values)
            if kind == "students" and "lesson_fee" in values:
                if not isinstance(values["lesson_fee"], str):
                    raise ValueError("action_invalid")
                currency = (
                    values.get("fee_currency")
                    or ops.entity(kind, record_id)["fee_currency"]
                    or repository.academy().currency
                )
                values["lesson_fee"] = (
                    minor_amount(values["lesson_fee"], currency)
                    if values["lesson_fee"].strip() not in ("", "0", "0.0")
                    else 0
                )
                values["fee_currency"] = currency
            previous = ops.entity(kind, record_id)
            previous.pop("id")
            previous.update(values)
            return ops.save_entity(kind, previous, record_id)

        def archive_entity(kind, record_id, archived=True):
            if type(archived) is not bool:
                raise ValueError("action_invalid")
            return edit_entity(kind, record_id, dict(active=int(not archived)))

        def add_lesson(student_id, teacher_id, starts, ends, room_id=None, instrument="", notes=""):
            return ops.save_lesson(
                dict(
                    student_id=student_id,
                    teacher_id=teacher_id,
                    starts=starts,
                    ends=ends,
                    room_id=room_id,
                    instrument=instrument,
                    notes=notes,
                )
            )

        def move_lesson(lesson_id, starts, ends):
            rows = [r for r in ops.lessons() if r["id"] == lesson_id]
            if not rows:
                raise ValueError("record_missing")
            row = rows[0]
            if row["attendance"] != "pending":
                raise ValueError("recorded_lesson")
            return ops.save_lesson(
                {k: row[k] for k in ("student_id", "teacher_id", "room_id", "instrument", "notes")}
                | dict(starts=starts, ends=ends),
                lesson_id,
            )

        def cancel_sessions(student_id, count, from_date, reason):
            integer(count, 1, 52)
            valid_date(from_date)
            if not reason.strip():
                raise ValueError("reason_required")
            now = (
                datetime.now(ZoneInfo(repository.academy().timezone))
                .replace(tzinfo=None)
                .isoformat(timespec="seconds")
            )
            lower = max(from_date + "T00:00:00", now)
            rows = [
                r
                for r in ops.lessons(student_id=student_id)
                if r["status"] == "scheduled" and r["starts"] >= lower
            ]
            if len(rows) < count:
                raise ValueError("record_missing")
            selected = rows[:count]
            if any(r["attendance"] != "pending" for r in selected):
                raise ValueError("recorded_lesson")
            for row in selected:
                ops.cancel_lesson(row["id"])
                repository.db.connection.execute(
                    "UPDATE lessons SET notes=? WHERE id=?",
                    ((row["notes"] + "\n" + reason).strip(), row["id"]),
                )
            return [r["id"] for r in selected]

        def cancel_lesson(lesson_id, reason):
            rows = [r for r in ops.lessons() if r["id"] == lesson_id and r["status"] == "scheduled"]
            if not rows:
                raise ValueError("record_missing")
            if rows[0]["attendance"] != "pending":
                raise ValueError("recorded_lesson")
            if not reason.strip():
                raise ValueError("reason_required")
            ops.cancel_lesson(lesson_id)
            repository.db.connection.execute(
                "UPDATE lessons SET notes=? WHERE id=?",
                ((rows[0]["notes"] + "\n" + reason).strip(), lesson_id),
            )

        def payment(student_id, amount, occurred, method="", reference="", note=""):
            return ops.add_transaction(
                student_id,
                "payment",
                minor_amount(str(amount), repository.academy().currency),
                repository.academy().currency,
                occurred,
                method,
                reference,
                note,
            )

        def charge(student_id, amount, occurred, reference="", note=""):
            return ops.add_transaction(
                student_id,
                "charge",
                minor_amount(str(amount), repository.academy().currency),
                repository.academy().currency,
                occurred,
                reference=reference,
                note=note,
            )

        def pay_invoice(invoice_id, amount, occurred, method=""):
            rows = [r for r in billing.invoices(occurred) if r["id"] == invoice_id]
            if not rows:
                raise ValueError("record_missing")
            return billing.pay(
                invoice_id, minor_amount(str(amount), rows[0]["currency"]), occurred, method
            )

        def add_plan(name, amount, interval=1):
            currency = repository.academy().currency
            return billing.add_plan(name, minor_amount(str(amount), currency), currency, interval)

        def theme(values):
            allowed = set(Theme().dictionary()) - {"logo", "banner", "background_image"}
            if not isinstance(values, dict) or not set(values) <= allowed:
                raise ValueError("action_invalid")
            current = repository.theme()
            for key, value in values.items():
                setattr(current, key, value)
            repository.save(repository.academy(), current, repository.language())

        def identity(values):
            allowed = {
                "name",
                "tagline",
                "address",
                "phone",
                "email",
                "website",
                "manager",
                "country",
                "currency",
                "timezone",
                "working_days",
                "opens",
                "closes",
            }
            if not isinstance(values, dict) or not set(values) <= allowed:
                raise ValueError("action_invalid")
            academy = repository.academy()
            for key, value in values.items():
                setattr(academy, key, value)
            repository.save(academy, repository.theme(), repository.language())

        def student_lessons(student_id, from_date="", through=""):
            if from_date:
                valid_date(from_date)
            if through:
                valid_date(through)
            return [
                dict(
                    id=r["id"],
                    student=r["student"],
                    teacher=r["teacher"],
                    starts=r["starts"],
                    ends=r["ends"],
                    status=r["status"],
                    attendance=r["attendance"],
                )
                for r in ops.lessons(student_id=student_id)
                if (not from_date or r["starts"][:10] >= from_date)
                and (not through or r["starts"][:10] <= through)
            ]

        def session_summary(student_id):
            student = ops.entity("students", student_id)
            now = datetime.now(ZoneInfo(repository.academy().timezone)).isoformat(
                timespec="seconds"
            )[:19]
            upcoming = [
                r
                for r in ops.lessons(student_id=student_id)
                if r["status"] == "scheduled" and r["starts"] >= now
            ]
            return dict(
                student=student["name"],
                remaining_sessions=len(upcoming),
                next_lesson=upcoming[0]["starts"] if upcoming else "—",
            )

        def navigate(page):
            if page not in self.pages:
                raise ValueError("action_invalid")
            return dict(page=page)

        def purchase_sessions(student_id, count, fee, occurred, paid="0", method=""):
            currency = repository.academy().currency
            return ops.purchase_sessions(
                student_id,
                count,
                minor_amount(fee, currency),
                currency,
                occurred,
                minor_amount(paid, currency) if paid.strip() not in ("", "0", "0.0") else 0,
                method,
            )

        def schedule_query(from_date, through):
            valid_date(from_date)
            valid_date(through)
            if from_date > through:
                raise ValueError("date_invalid")
            return [
                {
                    k: r[k]
                    for k in (
                        "id",
                        "student",
                        "teacher",
                        "room",
                        "starts",
                        "ends",
                        "status",
                        "attendance",
                    )
                }
                | {"live_state": live_state(r, clock(repository.academy())), "kind": r["kind"]}
                for r in ops.lessons()
                if from_date <= r["starts"][:10] <= through
            ]

        def finance_snapshot(day):
            from academy_os.experience import finance_view

            valid_date(day)
            view = finance_view(repository.db, repository.academy().currency, day)
            return dict(
                currency=repository.academy().currency,
                day=day,
                paid=view["paid"],
                charged=view["charged"],
                outstanding=sum(r["amount"] for r in view["debts"]),
                hours=view["hours"],
            )

        from academy_os.lesson_followup import LessonFollowup, configure_monthly

        followup = LessonFollowup(repository.db)

        def review_class(lesson_id, actual_minutes, state="present", charge_mode="none"):
            return followup.review(
                lesson_id, actual_minutes, state, charge_mode, repository.academy()
            )

        def session_payment(lesson_id, amount, occurred, method="cash"):
            row = next((r for r in followup.reviews() if r["lesson_id"] == lesson_id), None)
            if row is None:
                raise ValueError("record_missing")
            return followup.pay_lesson(
                lesson_id,
                minor_amount(str(amount), row["currency"]),
                method,
                repository.academy(),
                occurred,
            )

        def monthly_tuition(student_id, amount, starts):
            return configure_monthly(
                repository.db,
                repository.academy(),
                student_id,
                minor_amount(str(amount), repository.academy().currency),
                starts,
            )

        def session_payment_summary(student_id):

            student = ops.entity("students", student_id)
            rows = followup.reviews(student_id)
            charged = [r for r in rows if r["charged"] and not r["voided"]]
            return dict(
                student_id=student_id,
                student=student["name"],
                paid_sessions=sum(r["remaining"] == 0 for r in charged),
                unpaid_sessions=sum(r["remaining"] > 0 for r in charged),
                no_new_charge_sessions=sum(r["charge_mode"] == "none" for r in rows),
                basis="Explicitly linked session charges/payments only; "
                "unassigned history excluded",
            )

        def lesson_accounts(student_id):
            from babel.numbers import format_currency, get_currency_precision

            result = []
            for row in followup.reviews(student_id):
                currency = row["currency"]
                result.append(
                    dict(
                        student_id=row["student_id"],
                        student=row["student"],
                        starts=row["starts"],
                        actual_minutes=row["actual_minutes"],
                        charge_mode=row["charge_mode"],
                        charged=format_currency(
                            (0 if row["voided"] else row["charged"])
                            / 10 ** get_currency_precision(currency),
                            currency,
                        ),
                        paid=format_currency(
                            row["paid"] / 10 ** get_currency_precision(currency), currency
                        ),
                        remaining=format_currency(
                            row["remaining"] / 10 ** get_currency_precision(currency), currency
                        ),
                    )
                )
            return result

        writes = {
            "schedule_class": schedule_class,
            "finish_class": finish_class,
            "report_receipt": report_receipt,
            "confirm_receipt": confirm_receipt,
            "reject_receipt": reject_receipt,
            "close_classes": lambda reviews: workflow.closeout(repository, reviews),
            "policy_cancel": lambda lesson_id, reason: workflow.policy_cancel(
                repository, lesson_id, reason
            ),
            "calendar_move": lambda lesson_id, starts, series=False: move_from_calendar(
                repository.db, repository.academy(), lesson_id, starts, series
            ),
            "review_class": review_class,
            "session_payment": session_payment,
            "monthly_tuition": monthly_tuition,
            "register_students": register_students,
            "create_student": create_student,
            "create_teacher": create_teacher,
            "create_room": create_room,
            "edit_entity": edit_entity,
            "archive_entity": archive_entity,
            "delete_entity": ops.delete_entity,
            "add_lesson": add_lesson,
            "move_lesson": move_lesson,
            "cancel_lesson": cancel_lesson,
            "cancel_sessions": cancel_sessions,
            "attendance": ops.mark_attendance,
            "payment": payment,
            "charge": charge,
            "void_transaction": ops.void_transaction,
            "purchase_sessions": purchase_sessions,
            "add_plan": add_plan,
            "enroll": billing.enroll,
            "end_enrollment": billing.cancel,
            "generate_invoices": billing.generate,
            "pay_invoice": pay_invoice,
            "add_goal": journey.add_goal,
            "log_practice": journey.log,
            "assess": journey.assess,
            "add_piece": journey.add_piece,
            "change_stage": journey.change_state,
            "void_practice": journey.void,
            "save_equipment": equipment.save_equipment,
            "lend": equipment.lend,
            "return_loan": equipment.return_loan,
            "service": equipment.service,
            "repeat_lessons": scheduling.repeat,
            "create_weekly_rule": create_weekly_rule,
            "pause_weekly_rule": pause_weekly_rule,
            "makeup_lesson": makeup_lesson,
            "theme": theme,
            "identity": identity,
        }

        def daily_decisions():
            from academy_os.conductor import Conductor

            snapshot = Conductor(repository).snapshot()
            keys = ("key", "name", "when", "amount", "currency", "student_id")
            return dict(
                day=snapshot["now"][:10],
                count=snapshot["actionable"],
                pending=snapshot["pending"],
                items=[
                    {key: item[key] for key in keys if key in item}
                    for item in snapshot["items"]
                    if not item["deferred"]
                ][:20],
            )

        reads = {
            "app_help": app_help,
            "manager_query": manager_query,
            "daily_decisions": daily_decisions,
            "academy_signals": lambda: workflow.insights(repository),
            "academy_rules": lambda: workflow.rules(repository),
            "lesson_accounts": lesson_accounts,
            "session_payment_summary": session_payment_summary,
            "weekly_timetable": weekly.rules,
            "schedule_query": schedule_query,
            "finance_snapshot": finance_snapshot,
            "student_insight": student_insight,
            "student_lessons": student_lessons,
            "session_summary": session_summary,
            "find_slots": scheduling.slots,
            "navigate": navigate,
            "list_students": lambda: [
                {
                    "id": r["id"],
                    "name": r["name"],
                    "instrument": r["instrument"],
                    "active": r["active"],
                }
                for r in ops.entities("students", include_archived=True)
            ],
        }
        return writes, reads

    def catalog(self):
        writes, reads = self.registry(self.repo)
        return {
            name: dict(
                writes=name in writes,
                parameters={
                    key: ("required" if value.default is inspect.Parameter.empty else value.default)
                    for key, value in inspect.signature(function).parameters.items()
                },
            )
            for name, function in (writes | reads).items()
        }

    def validate(self, actions, max_actions=8):
        if not isinstance(actions, list) or not 1 <= len(actions) <= max_actions:
            raise ValueError("action_invalid")
        writes, reads = self.registry(self.repo)
        seen = set()
        new_people = set()
        for action in actions:
            if (
                not isinstance(action, dict)
                or set(action) != {"tool", "args"}
                or action["tool"] not in writes | reads
                or not isinstance(action["args"], dict)
            ):
                raise ValueError("action_invalid")
            signature = json.dumps(action, sort_keys=True, ensure_ascii=False)
            if signature in seen:
                raise ValueError("action_duplicate")
            seen.add(signature)
            if action["tool"] in ("create_student", "create_teacher"):
                identity = (action["tool"], str(action["args"].get("name", "")).strip().casefold())
                if identity in new_people:
                    raise ValueError("action_duplicate")
                new_people.add(identity)
            try:
                inspect.signature((writes | reads)[action["tool"]]).bind(**action["args"])
            except TypeError as exc:
                raise ValueError("action_invalid") from exc
            if len(json.dumps(action)) > (
                100000 if action["tool"] == "register_students" else 20000
            ):
                raise ValueError("action_invalid")
        from academy_os.copilot_contract import check_references

        check_references(actions)
        return any(a["tool"] in writes for a in actions)

    def execute(self, repository, actions):
        from academy_os.copilot_contract import resolved_arguments

        writes, reads = self.registry(repository)
        results = []
        for action in actions:
            arguments = resolved_arguments(action["args"], results)
            result = (writes | reads)[action["tool"]](**arguments)
            results.append(dict(tool=action["tool"], result=result))
        return tuple(results)

    def preview(self, actions, max_actions=8):
        from academy_os.agenda import clock

        self._effective_at = clock(self.repo.academy())
        writing = self.validate(actions, max_actions)
        connection = self.repo.db.connection
        joined = Repository(JoinedDatabase(self.repo.db))
        connection.execute("BEGIN IMMEDIATE")
        revision = self.revision()
        try:
            results = self.execute(joined, actions)
            changes = tuple(
                Operations(joined.db).rows(
                    "SELECT entity,record_id,operation,before_json,after_json "
                    "FROM audit_events WHERE id>? ORDER BY id",
                    (revision,),
                )
            )
        finally:
            connection.rollback()
        plan = Preview(
            str(uuid.uuid4()),
            revision,
            tuple(copy.deepcopy(actions)),
            changes,
            results,
            writing,
            getattr(self.repo.db, "actor", "system"),
            self._effective_at.isoformat(),
        )
        if writing:
            self.pending[plan.token] = copy.deepcopy(plan)
        return plan

    def apply(self, token):
        from academy_os.copilot_contract import reviewed_effects

        if token not in self.pending:
            raise ValueError("plan_stale")
        plan = self.pending[token]
        self._effective_at = datetime.fromisoformat(plan.effective_at)
        if plan.actor != getattr(self.repo.db, "actor", "system"):
            raise ValueError("plan_stale")
        with self.repo.db.connection:
            self.repo.db.connection.execute("BEGIN IMMEDIATE")
            if self.revision() != plan.fingerprint:
                raise ValueError("plan_stale")
            joined = Repository(JoinedDatabase(self.repo.db))
            results = self.execute(joined, plan.actions)
            changes = tuple(
                Operations(joined.db).rows(
                    "SELECT entity,record_id,operation,before_json,after_json "
                    "FROM audit_events WHERE id>? ORDER BY id",
                    (plan.fingerprint,),
                )
            )
            if (
                reviewed_effects(changes) != reviewed_effects(plan.changes)
                or results != plan.results
            ):
                raise ValueError("plan_stale")
            self.repo.db.connection.execute(
                "INSERT INTO assistant_runs(id,plan_json,event_start,event_end) VALUES(?,?,?,?)",
                (
                    plan.token,
                    json.dumps(plan.actions, ensure_ascii=False),
                    plan.fingerprint + 1,
                    self.revision(),
                ),
            )
        del self.pending[token]
        return results

    def resolve_student(self, name):
        matches = [
            r
            for r in Operations(self.repo.db).entities("students", include_archived=True)
            if r["name"].casefold() == name.strip().casefold()
        ]
        if len(matches) != 1:
            raise ValueError("student_ambiguous")
        return matches[0]["id"]

    def shortcut(self, prompt, day):
        text = prompt.strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
        if text.startswith("{"):
            document = json.loads(text)
            if set(document) != {"actions"}:
                raise ValueError("action_invalid")
            return document["actions"]

        count_match = re.fullmatch(
            r"(?:how many (?:upcoming |remaining )?(?:sessions|lessons) "
            r"(?:does |for )?(.+?)(?: have)?|"
            r"combien de (?:séances|cours) (?:restent pour |pour )(.+?)|"
            r"(?:جلسات|جلسه‌های)\s+(.+?)\s+(?:چندتاست|چند تاست|چند تا مانده|چندتا مونده))[؟?]?",
            text,
            re.I,
        )
        if count_match:
            name = next(value for value in count_match.groups() if value)
            return [dict(tool="session_summary", args=dict(student_id=self.resolve_student(name)))]
        match = re.fullmatch(
            r"(?:add student|ajouter (?:un |une )?(?:élève|eleve))\s+(.+?)(?:\s*[|]\s*(.+))?",
            text,
            re.I,
        )
        if not match:
            match = re.fullmatch(r"(?:شاگرد|هنرجو)\s+(.+?)\s+اضافه کن", text)
        if match:
            return [
                dict(
                    tool="create_student",
                    args=dict(
                        name=match[1], instrument=(match[2] or "") if match.lastindex > 1 else ""
                    ),
                )
            ]
        match = re.fullmatch(r"جلسات\s+(.+?)\s+(?:را\s+)?(?:بگو|نشان بده|چندتاست)[؟?]?", text)
        if not match:
            match = re.fullmatch(r"(?:show lessons for|cours de|جلسات)\s+(.+)", text, re.I)
        if match:
            return [
                dict(tool="student_lessons", args=dict(student_id=self.resolve_student(match[1])))
            ]
        match = re.fullmatch(r"جلسات\s+(.+?)\s+(?:را\s+)?(\d+)\s+(?:تا\s+)?کم کن", text)
        if match:
            return [
                dict(
                    tool="cancel_sessions",
                    args=dict(
                        student_id=self.resolve_student(match[1]),
                        count=int(match[2]),
                        from_date=day,
                        reason="Requested via assistant",
                    ),
                )
            ]
        match = re.fullmatch(
            r"(?:cancel|annuler)\s+(\d+)\s+(?:upcoming lessons for|cours de)\s+(.+)", text, re.I
        )
        if match:
            return [
                dict(
                    tool="cancel_sessions",
                    args=dict(
                        student_id=self.resolve_student(match[2]),
                        count=int(match[1]),
                        from_date=day,
                        reason="Requested via assistant",
                    ),
                )
            ]
        match = re.fullmatch(r"(?:شاگرد|هنرجو)\s+(.+?)\s+(?:حذف|آرشیو) کن", text)
        if not match:
            match = re.fullmatch(r"(?:archive student|archiver élève)\s+(.+)", text, re.I)
        if match:
            return [
                dict(
                    tool="archive_entity",
                    args=dict(kind="students", record_id=self.resolve_student(match[1])),
                )
            ]
        match = re.fullmatch(r"(?:log practice|noter pratique)\s+(.+?)\s*[|]\s*(\d+)", text, re.I)
        if match:
            return [
                dict(
                    tool="log_practice",
                    args=dict(
                        student_id=self.resolve_student(match[1]),
                        occurred=day,
                        minutes=int(match[2]),
                    ),
                )
            ]
        return None
