"""Owned, lazy, CPU-only llama.cpp runtime shipped beside the Windows executable."""

import atexit
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.request import ProxyHandler, Request, build_opener

from academy_os.local_ai import NoRedirect, system_prompt

MODEL = "Qwen3.5-2B-Q4_K_M.gguf"


def asset_directory():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent / "ai"
    return Path(__file__).resolve().parents[2] / "ai"


def available():
    root = asset_directory()
    return (root / MODEL).is_file() and (root / "runtime" / "llama-server.exe").is_file()


def planning_schema(catalog):
    variants = []
    integers = {
        "record_id",
        "target_minutes",
        "count",
        "minutes",
        "actual_minutes",
        "weeks",
        "capacity",
        "duration",
        "year",
        "month",
    }
    objects = {"values", "scores"}
    for tool, spec in catalog.items():
        fields = {}
        required = []
        for key, default in spec["parameters"].items():
            if default == "required":
                required.append(key)
            if key in objects:
                field = {"type": "object", "additionalProperties": True}
            elif key == "reviews":
                field = {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 25,
                    "items": {
                        "type": "object",
                        "properties": {
                            "lesson_id": {"type": "integer"},
                            "actual_minutes": {"type": "integer"},
                            "state": {"type": "string", "enum": ["present", "absent", "excused"]},
                            "charge_mode": {"type": "string", "enum": ["none", "extra", "full"]},
                        },
                        "required": ["lesson_id", "actual_minutes", "state"],
                        "additionalProperties": False,
                    },
                }
            elif key == "students":
                person_fields = {
                    key: {
                        "type": "integer"
                        if key in {"teacher_id", "duration_minutes", "purchased_sessions"}
                        else "string"
                    }
                    for key in (
                        "name",
                        "instrument",
                        "level",
                        "phone",
                        "email",
                        "guardian",
                        "birthday",
                        "address",
                        "notes",
                        "teacher_id",
                        "duration_minutes",
                        "lesson_fee",
                        "fee_currency",
                        "purchased_sessions",
                    )
                }
                field = {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": 25,
                    "items": {
                        "type": "object",
                        "properties": person_fields,
                        "required": ["name"],
                        "additionalProperties": False,
                    },
                }
            elif key.endswith("_id") or key in integers or type(default) is int:
                field = {"type": ["integer", "null"] if default is None else "integer"}
            elif type(default) is bool:
                field = {"type": "boolean"}
            elif key == "bill":
                field = {"type": ["boolean", "null"]}
            else:
                field = {"type": "string"}
            if key in {
                "from_date",
                "through",
                "occurred",
                "due",
                "service_due",
                "next_due",
                "birthday",
                "day",
            } or (
                key == "starts"
                and tool
                not in {
                    "add_lesson",
                    "move_lesson",
                    "repeat_lessons",
                    "schedule_class",
                    "create_weekly_rule",
                    "makeup_lesson",
                }
            ):
                field = {"type": "string", "pattern": "^(?:[0-9]{4}-[0-9]{2}-[0-9]{2})?$"}
            if key in {"starts", "ends"} and tool in {
                "add_lesson",
                "move_lesson",
                "repeat_lessons",
                "schedule_class",
                "create_weekly_rule",
                "makeup_lesson",
            }:
                field = {
                    "type": "string",
                    "pattern": r"^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}$",
                }
            if key in {
                "student_id",
                "teacher_id",
                "room_id",
                "lesson_id",
                "report_id",
                "payment_id",
            }:
                reference = {
                    "type": "object",
                    "properties": {"from_action": {"type": "integer", "minimum": 0, "maximum": 7}},
                    "required": ["from_action"],
                    "additionalProperties": False,
                }
                field = {"anyOf": [field, reference]}
            if tool == "manager_query" and key == "kind":
                field = {
                    "type": "string",
                    "enum": [
                        "debtors",
                        "credits",
                        "receipts",
                        "absences",
                        "unreviewed",
                        "students",
                    ],
                }
            if key == "attendance_state":
                field = {"type": "string", "enum": ["present", "absent", "excused"]}
            fields[key] = field
        variants.append(
            {
                "type": "object",
                "properties": {
                    "tool": {"const": tool},
                    "args": {
                        "type": "object",
                        "properties": fields,
                        "required": required,
                        "additionalProperties": False,
                    },
                },
                "required": ["tool", "args"],
                "additionalProperties": False,
            }
        )
    return {
        "anyOf": [
            {
                "type": "object",
                "properties": {
                    "actions": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 8,
                        "items": {"oneOf": variants},
                    },
                    "clarification": {"const": ""},
                },
                "required": ["actions", "clarification"],
                "additionalProperties": False,
            },
            {
                "type": "object",
                "properties": {
                    "actions": {"type": "array", "maxItems": 0},
                    "clarification": {"type": "string", "minLength": 1},
                },
                "required": ["actions", "clarification"],
                "additionalProperties": False,
            },
        ]
    }


def request_catalog(prompt, catalog):
    """Keep common single-intent requests small; complex requests retain all actions."""
    source = prompt.casefold()
    if any(
        k in source
        for k in (
            "and also",
            ";",
            " puis ",
            " then ",
            "and book",
            "and schedule",
            "و همچنین",
            "بعدش",
            "سپس",
        )
    ):
        if any(k in source for k in ("register", "inscris", "inscrire", "ثبت", "اضافه")):
            candidates = {"create_student", "register_students", "create_teacher", "create_room"}
            if any(
                k in source for k in ("class", "lesson", "book", "schedule", "cours", "کلاس", "جلس")
            ):
                candidates.update({"schedule_class", "create_weekly_rule", "student_lessons"})
            if any(
                k in source
                for k in ("paid", "payment", "received", "virement", "payé", "پرداخت", "واریز")
            ):
                candidates.update({"report_receipt", "payment"})
            return {k: v for k, v in catalog.items() if k in candidates}
        return catalog
    if any(
        k in source
        for k in (
            "debtors",
            "outstanding",
            "unreviewed",
            "pending receipts",
            "absences",
            "débiteurs",
            "impayé",
            "absences",
            "بدهکار",
            "غایب",
            "غیبت",
            "واریزی",
        )
    ):
        candidates = (
            "manager_query",
            "student_insight",
            "report_receipt",
            "confirm_receipt",
            "reject_receipt",
        )
        return {k: catalog[k] for k in candidates if k in catalog}
    if any(
        k in source for k in ("says", "reported", "unverified", "sent", "dit avoir", "گفته", "میگه")
    ) and any(
        k in source
        for k in ("paid", "payment", "transfer", "sent", "virement", "payé", "واریز", "پرداخت")
    ):
        return {k: catalog[k] for k in ("report_receipt", "student_insight") if k in catalog}
    if any(
        k in source for k in ("finished", "completed", "terminé", "terminée", "تمام شد", "تموم شد")
    ):
        return {
            k: catalog[k]
            for k in ("finish_class", "student_lessons", "schedule_query")
            if k in catalog
        }
    candidates = None
    if any(
        k in source for k in ("register", "inscris", "nouvel élève", "new student", "هنرجوی جدید")
    ):
        candidates = (
            ("create_student", "register_students")
            if any(k in source for k in ("students", "élèves", "هنرجوها", "شاگردها"))
            else ("create_student",)
        )
    elif any(k in source for k in ("cancel", "annuler", "لغو", "کم کن")) and any(
        k in source for k in ("session", "lesson", "cours", "جلس")
    ):
        candidates = ("cancel_sessions", "cancel_lesson")
    elif any(k in source for k in ("how many", "combien", "چند")) and any(
        k in source for k in ("session", "lesson", "cours", "جلس")
    ):
        candidates = ("session_summary", "student_insight")
    elif any(
        k in source
        for k in (
            "paid",
            "payment",
            "attendance",
            "balance",
            "payé",
            "paiement",
            "پرداخت",
            "حضور",
            "پروفایل",
        )
    ) and any(
        k in source
        for k in (
            "how",
            "show",
            "tell",
            "give",
            "history",
            "combien",
            "montre",
            "چقدر",
            "چند",
            "بگو",
            "وضعیت",
        )
    ):
        candidates = ("student_insight",)
    if candidates is None:
        if re.match(
            r"^(?:show|tell|give|how|what|when|which|who|list|montre|affiche|quels?|qui|combien|بگو|نشون|چند|چه|کدوم)\b",
            source,
        ):
            return {k: v for k, v in catalog.items() if not v["writes"]}
        categories = (
            (
                ("monthly tuition", "recurring tuition", "شهریه ماهانه"),
                ("monthly_tuition", "lesson_accounts", "student_insight"),
            ),
            (("actual duration", "review class", "مدت واقعی"), ("review_class", "lesson_accounts")),
            (
                ("payment", "paid", "pay ", "paiement", "پرداخت", "دریافتی"),
                (
                    "payment",
                    "charge",
                    "student_insight",
                    "finance_snapshot",
                    "pay_invoice",
                    "session_payment",
                    "lesson_accounts",
                ),
            ),
            (
                ("student", "élève", "شاگرد", "هنرجو", "دانش آموز"),
                (
                    "create_student",
                    "register_students",
                    "edit_entity",
                    "archive_entity",
                    "student_insight",
                    "student_lessons",
                    "list_students",
                ),
            ),
            (
                ("lesson", "class", "schedule", "weekly", "cours", "کلاس", "جلس", "برنامه"),
                (
                    "add_lesson",
                    "schedule_class",
                    "finish_class",
                    "repeat_lessons",
                    "create_weekly_rule",
                    "makeup_lesson",
                    "pause_weekly_rule",
                    "weekly_timetable",
                    "move_lesson",
                    "cancel_lesson",
                    "find_slots",
                    "schedule_query",
                    "attendance",
                    "review_class",
                    "close_classes",
                    "calendar_move",
                    "policy_cancel",
                    "lesson_accounts",
                ),
            ),
        )
        matched = []
        for words, tools in categories:
            if any(word in source for word in words):
                matched.extend(tools)
        candidates = tuple(dict.fromkeys(matched)) or None
    return {k: catalog[k] for k in candidates if k in catalog} if candidates else catalog


def compact_context(context, prompt):
    result = dict(context)
    for key, value in context.items():
        if isinstance(value, list):
            matches = [
                r
                for r in value
                if isinstance(r, dict)
                and r.get("name", "")
                and re.search(r"(?<!\w)" + re.escape(r["name"]) + r"(?!\w)", prompt, re.I)
            ]
            others = [r for r in value if r not in matches]
            result[key] = (matches + others)[:25]
    result["lookup_incomplete"] = context.get("lookup_incomplete", False) or any(
        result[k] != v for k, v in context.items()
    )
    while len(json.dumps(result, ensure_ascii=False).encode()) > 12000:
        key = max(
            (k for k in result if isinstance(result[k], list)),
            key=lambda k: len(json.dumps(result[k])),
            default=None,
        )
        if key is None or not result[key]:
            raise ValueError("action_invalid")
        result[key].pop()
        result["lookup_incomplete"] = True
    return result


def constrain_names(schema, prompt):
    from academy_os.copilot_literals import registration_literals

    values = registration_literals(prompt)
    variants = schema["anyOf"][0]["properties"]["actions"]["items"]["oneOf"]
    for variant in variants:
        if variant["properties"]["tool"]["const"] == "create_student":
            arguments = variant["properties"]["args"]
            for key, value in values.items():
                arguments["properties"][key] = {"const": value}
                if key not in arguments["required"]:
                    arguments["required"].append(key)


def constrain_student(schema, context, prompt):
    parts = re.split(r"\bthen\b|\bpuis\b|بعدش|سپس|;", prompt, flags=re.I)
    if len(parts) == 2 and re.search(r"register|inscri|ثبت|اضافه", parts[0], re.I):
        from academy_os.copilot_context import normalized_name

        people = context.get("students", [])
        existing = [
            r
            for r in people
            if re.search(
                r"(?<!\w)" + re.escape(normalized_name(r["name"])) + r"(?!\w)",
                normalized_name(parts[1]),
            )
        ]
        variants = schema["anyOf"][0]["properties"]["actions"]["items"]["oneOf"]
        if not existing and not re.search(r"students|élèves|هنرجوها|شاگردها", parts[0], re.I):
            for variant in variants:
                if variant["properties"]["tool"]["const"] in {"schedule_class", "add_lesson"}:
                    variant["properties"]["args"]["properties"]["student_id"] = {
                        "const": {"from_action": 0}
                    }
        return
    if len(parts) > 1:
        return
    matches = [
        r
        for r in context.get("students", [])
        if isinstance(r, dict)
        and r.get("name")
        and re.search(r"(?<!\w)" + re.escape(r["name"]) + r"(?!\w)", prompt, re.I)
    ]
    if len(matches) == 1:
        for variant in schema["anyOf"][0]["properties"]["actions"]["items"]["oneOf"]:
            args = variant["properties"]["args"]
            if "student_id" in args.get("required", []):
                args["properties"]["student_id"] = {"const": matches[0]["id"]}


def grounded_proposal(prompt, result, language, context=None):
    """Names in new people must be supplied by the user, never invented by the model."""
    source = " ".join(prompt.casefold().split())
    unique = []
    from academy_os.copilot_grounding import grounded_literals

    if not grounded_literals(prompt, result["actions"]):
        return dict(
            actions=[],
            clarification="Specify the fee, amount or class duration; I will not assume a value."
            if language == "en"
            else "Précisez le tarif, le montant ou la durée exacte ; aucune valeur supposée.",
        )
    if context is not None:
        from academy_os.copilot_context import normalized_name
        from academy_os.copilot_contract import check_references

        candidates = [
            r
            for r in context.get("students", [])
            if r["id"] in context.get("matched_student_ids", [])
        ]
        full = [
            r
            for r in candidates
            if re.search(
                r"(?<!\w)" + re.escape(normalized_name(r["name"])) + r"(?!\w)",
                normalized_name(prompt),
            )
        ]
        ids = [a.get("args", {}).get("student_id") for a in result["actions"]]
        if (
            len(candidates) > 1
            and not full
            and any(type(i) is int for i in ids)
            and not re.search(r"\bboth\b|\ball\b|\btous\b|هر دو|همه", prompt, re.I)
        ):
            names = ", ".join(r["name"] + " (#" + str(r["id"]) + ")" for r in candidates)
            return dict(
                actions=[],
                clarification=("Which student: " if language == "en" else "Quel élève : ")
                + names
                + "?",
            )

        try:
            check_references(result["actions"])
            mappings = {
                "student_id": "students",
                "teacher_id": "teachers",
                "room_id": "rooms",
                "lesson_id": "lessons",
                "report_id": "receipt_reports",
            }
            for action in result["actions"]:
                for parameter, table in mappings.items():
                    value = action.get("args", {}).get(parameter)
                    if type(value) is int and value not in {
                        r["id"] for r in context.get(table, [])
                    }:
                        raise ValueError("unknown_context_id")
        except (ValueError, KeyError, TypeError):
            return dict(
                actions=[],
                clarification="Identify the exact student, teacher or class from the local records."
                if language == "en"
                else "Précisez l’élève, le professeur ou le cours parmi les données retrouvées.",
            )
    for action in result["actions"]:
        if action.get("tool") == "register_students":
            people = action.get("args", {}).get("students", [])
            if not isinstance(people, list) or any(
                not isinstance(person, dict)
                or not person.get("name")
                or " ".join(person["name"].casefold().split()) not in source
                for person in people
            ):
                return {
                    "actions": [],
                    "clarification": "Please provide the exact student names."
                    if language == "en"
                    else "Indiquez les noms exacts des élèves.",
                }
        if action in unique:
            if action.get("tool") in {"create_student", "create_teacher", "create_room"}:
                continue
            question = (
                "La proposition contient une action répétée. Précisez les quantités ou références."
                if language == "fr"
                else "The proposal repeats an action. Please specify counts or distinct references."
            )
            return {"actions": [], "clarification": question}
        unique.append(action)
        if action.get("tool") in {"create_student", "create_teacher"}:
            name = action.get("args", {}).get("name", "")
            generic = {
                "new student",
                "student",
                "a student",
                "new teacher",
                "teacher",
                "nouvel élève",
                "élève",
                "un élève",
                "هنرجو",
                "هنرجوی جدید",
                "شاگرد جدید",
                "شاگرد",
            }
            if (
                not name
                or " ".join(name.casefold().split()) not in source
                or " ".join(name.casefold().split()) in generic
            ):
                question = (
                    "Indiquez le nom exact de la personne à inscrire."
                    if language == "fr"
                    else "Please provide the exact name of the person to register."
                )
                return {"actions": [], "clarification": question}
    return dict(result, actions=unique)


class Runtime:
    def __init__(self):
        self.process = None
        self.lock = threading.RLock()
        self.endpoint = None
        self.key = None
        self.last_used = 0
        self.timer = None
        self.opener = build_opener(ProxyHandler({}), NoRedirect())

    def cancel(self):
        # Interrupt a pending HTTP request without waiting for its planning lock.
        process = self.process
        if process and process.poll() is None:
            process.terminate()

    def close(self):
        with self.lock:
            if self.timer:
                self.timer.cancel()
                self.timer = None
            if self.process:
                self.process.terminate()
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
                self.process = None
            self.endpoint = None
            self.key = None

    def idle(self):
        with self.lock:
            if time.monotonic() - self.last_used >= 120:
                self.close()

    def start(self):
        if self.process and self.process.poll() is None:
            return
        self.close()
        if not available():
            raise ValueError("bundled_ai_missing")
        root = asset_directory()
        with socket.socket() as port_socket:
            port_socket.bind(("127.0.0.1", 0))
            port = port_socket.getsockname()[1]
        self.key = secrets.token_urlsafe(32)
        self.endpoint = f"http://127.0.0.1:{port}"
        command = [
            str(root / "runtime" / "llama-server.exe"),
            "-m",
            str(root / MODEL),
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
            "--api-key",
            self.key,
            "--alias",
            "academy-copilot",
            "-c",
            "8192",
            "-np",
            "1",
            "-ngl",
            "0",
            "-t",
            str(max(1, min(4, (os.cpu_count() or 2) // 2))),
            "-ub",
            "128",
            "--no-webui",
            "--log-disable",
            "--offline",
            "--jinja",
        ]
        # Never expose the inherited developer network/cache/model configuration.
        environment = {k: v for k, v in os.environ.items() if not k.startswith("LLAMA_")}
        environment.pop("HF_TOKEN", None)
        self.process = subprocess.Popen(
            command,
            cwd=root / "runtime",
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            if self.process.poll() is not None:
                self.close()
                raise ValueError("ai_unavailable")
            try:
                request = Request(
                    self.endpoint + "/health", headers={"Authorization": "Bearer " + self.key}
                )
                with self.opener.open(request, timeout=1) as response:
                    if response.status == 200:
                        return
            except OSError:
                time.sleep(0.2)
        self.close()
        raise ValueError("ai_unavailable")

    def plan(self, prompt, context, catalog, language, **unused):
        with self.lock:
            try:
                self.start()
                context = compact_context(context, prompt)
                catalog = request_catalog(prompt, catalog)
                schema = planning_schema(catalog)
                constrain_names(schema, prompt)
                constrain_student(schema, context, prompt)
                document = dict(
                    model="academy-copilot",
                    temperature=0,
                    max_tokens=1100,
                    chat_template_kwargs={"enable_thinking": False},
                    messages=[
                        dict(role="system", content=system_prompt(catalog, language)),
                        dict(
                            role="user",
                            content=json.dumps(
                                dict(request=prompt, lookup_data=context), ensure_ascii=False
                            ),
                        ),
                    ],
                    response_format={"type": "json_object", "schema": schema},
                )
                request = Request(
                    self.endpoint + "/v1/chat/completions",
                    data=json.dumps(document).encode(),
                    headers={
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + self.key,
                    },
                    method="POST",
                )
                with self.opener.open(request, timeout=90) as response:
                    raw = response.read(1_000_001)
                if len(raw) > 1_000_000:
                    raise ValueError("ai_unavailable")
                response = json.loads(raw)
                if response["choices"][0]["finish_reason"] != "stop":
                    raise ValueError("action_invalid")
                result = json.loads(response["choices"][0]["message"]["content"])
                if set(result) != {"actions", "clarification"} or not isinstance(
                    result["clarification"], str
                ):
                    raise ValueError("action_invalid")
                if not isinstance(result["actions"], list) or (
                    result["actions"] and result["clarification"]
                ):
                    raise ValueError("action_invalid")
                return grounded_proposal(prompt, result, language, context)
            except (OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
                raise ValueError("ai_unavailable") from exc
            finally:
                self.last_used = time.monotonic()
                if self.timer:
                    self.timer.cancel()
                self.timer = threading.Timer(125, self.idle)
                self.timer.daemon = True
                self.timer.start()


runtime = Runtime()
atexit.register(runtime.close)


def plan(**arguments):
    return runtime.plan(**arguments)
