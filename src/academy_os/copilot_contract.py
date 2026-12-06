"""Typed dependencies and stable reviewed business effects for Copilot plans."""

import copy
import json

CREATORS = {
    "student_id": {"create_student"},
    "teacher_id": {"create_teacher"},
    "room_id": {"create_room"},
    "lesson_id": {"add_lesson", "makeup_lesson", "schedule_class"},
    "report_id": {"report_receipt"},
    "payment_id": {"payment", "confirm_receipt"},
}
GENERATED = {
    "receipt_reports": {"created", "reviewed"},
    "class_state": {"changed_at"},
    "trash_items": {"deleted_at"},
    "month_checklists": {"confirmed_at"},
}


def check_references(actions):
    for index, action in enumerate(actions):
        for key, value in action["args"].items():
            if not isinstance(value, dict) or "from_action" not in value:
                continue
            ref = value.get("from_action")
            if (
                set(value) != {"from_action"}
                or type(ref) is not int
                or not 0 <= ref < index
                or actions[ref]["tool"] not in CREATORS.get(key, set())
            ):
                raise ValueError("copilot_reference_invalid")


def resolved_arguments(arguments, results):
    resolved = copy.deepcopy(arguments)
    for key, value in arguments.items():
        if isinstance(value, dict) and set(value) == {"from_action"}:
            identity = results[value["from_action"]]["result"]
            if type(identity) is not int or identity < 1:
                raise ValueError("copilot_reference_invalid")
            resolved[key] = identity
    return resolved


def reviewed_effects(changes):
    """Ignore only generated audit metadata; retain every business field and ordering."""
    result = []
    for row in changes:
        row = dict(row)
        ignored = GENERATED.get(row["entity"], set())
        for key in ("before_json", "after_json"):
            payload = json.loads(row[key]) if row[key] else None
            if payload is not None:
                row[key] = {k: v for k, v in payload.items() if k not in ignored}
        result.append(row)
    return result
