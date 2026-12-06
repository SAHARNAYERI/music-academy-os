"""Readable grounded steps alongside the complete record-level audit."""

import json

from academy_os.business import Operations, minor_amount
from academy_os.copilot_contract import resolved_arguments


def plan_summary(repo, plan, tr, tool_label):
    from academy_os.operations_ui import money

    ops = Operations(repo.db)
    people = {
        kind: {r["id"]: r["name"] for r in ops.entities(kind, include_archived=True)}
        for kind in ("students", "teachers", "rooms")
    }
    lines = []
    currency = repo.academy().currency
    for index, step in enumerate(plan.actions):
        args = resolved_arguments(step["args"], plan.results[:index])
        tool = step["tool"]
        if tool in {"create_student", "create_teacher", "create_room"}:
            kind = {
                "create_student": "students",
                "create_teacher": "teachers",
                "create_room": "rooms",
            }[tool]
            people[kind][plan.results[index]["result"]] = args["name"]
        name = args.get("name") or people["students"].get(args.get("student_id"), "")
        if tool in {"edit_entity", "archive_entity"}:
            name = people.get(args.get("kind"), {}).get(args.get("record_id"), "")
        lines.append(str(index + 1) + ". " + tool_label(tr, tool) + (" · " + name if name else ""))
        details = []
        for field in ("instrument", "occurred", "reference", "reason", "attendance_state"):
            if args.get(field):
                details.append(str(args[field]))
        if args.get("teacher_id") in people["teachers"]:
            details.append(people["teachers"][args["teacher_id"]])
        if args.get("starts"):
            details.append(args["starts"][:16].replace("T", " "))
        minutes = args.get("actual_minutes", args.get("minutes"))
        if minutes is not None:
            details.append(str(minutes) + " min")
        for key in ("lesson_fee", "amount"):
            if args.get(key) not in (None, ""):
                unit = args.get("fee_currency") or currency
                amount = (
                    0
                    if str(args[key]).strip() in {"0", "0.0"}
                    else minor_amount(str(args[key]), unit)
                )
                details.append(money(amount, unit, tr))
        if tool == "finish_class":
            details.append(
                tr("review_total") + " · " + money(plan.results[index]["result"], currency, tr)
            )
        if tool in {"add_lesson", "schedule_class"}:
            for change in plan.changes:
                if change["entity"] == "class_state" and change["after_json"]:
                    state = json.loads(change["after_json"])
                    if state["lesson_id"] == plan.results[index]["result"]:
                        details.append(
                            tr("class_fixed")
                            + " · "
                            + money(state["fixed_fee"], state["currency"] or currency, tr)
                        )
        if args.get("values"):
            details.extend(str(k) + ": " + str(v) for k, v in args["values"].items())
        if details:
            lines.append("   " + " · ".join(details))
        lines.append("")
    return "\n".join(lines).strip()
