"""Check explicit money and duration literals before a model proposal reaches review."""

import re
from decimal import Decimal


def numeric_text(value):
    return (
        str(value)
        .translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩٫", "01234567890123456789."))
        .replace(",", ".")
    )


def supplied_minutes(prompt):
    source = numeric_text(prompt).casefold()
    values = set()
    for match in re.finditer(
        r"(?<![\w.])(\d+(?:\.\d+)?)\s*[- ]?\s*(minutes?|mins?\b|heures?|hours?|hrs?\b|دقیقه|ساعت)",
        source,
    ):
        scale = 60 if match[2].startswith(("hour", "hr", "heure", "ساعت")) else 1
        value = Decimal(match[1]) * scale
        if value == int(value):
            values.add(int(value))
    for phrase, value in {
        "one hour": 60,
        "an hour": 60,
        "une heure": 60,
        "یک ساعت": 60,
        "half an hour": 30,
        "نیم ساعت": 30,
    }.items():
        if phrase in source:
            values.add(value)
    return values


def grounded_literals(prompt, actions):
    from academy_os.copilot_literals import registration_literals

    source = numeric_text(prompt).casefold()
    numbers = {Decimal(value) for value in re.findall(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])", source)}
    expected = registration_literals(prompt)
    if "lesson_fee" in expected:
        numbers.add(Decimal(expected["lesson_fee"]))
    financial_source = re.sub(r"\b\d{4}-\d{2}-\d{2}\b|#\d+|\b\d{1,2}:\d{2}\b", " ", source)
    financial_source = re.sub(
        r"(?:student|class|lesson|invoice|report|شاگرد|هنرجو|کلاس|گزارش)\s*\d+",
        " ",
        financial_source,
    )
    financial_source = re.sub(
        r"\d+\s*[- ]?\s*(?:minutes?|mins?|hours?|lessons?|sessions?|دقیقه|جلسه|ساعت)",
        " ",
        financial_source,
    )
    amounts = {
        Decimal(value)
        for value in re.findall(
            r"(?<![\w.])\d+(?:\.\d+)?(?=$|[^\w.]|[a-z]{3}\b|یورو\b|دلار\b)", financial_source
        )
    }
    durations = supplied_minutes(prompt)
    creates = [a for a in actions if a.get("tool") == "create_student"]
    if len(creates) == 1:
        for key, value in expected.items():
            actual = creates[0]["args"].get(key)
            if str(actual).casefold() != str(value).casefold():
                return False
    for action in actions:
        args = action.get("args", {})
        if action["tool"] == "create_student" and str(args.get("lesson_fee", "")).strip() not in {
            "",
            "0",
            "0.0",
        }:
            if not any(
                word in source for word in ("fee", "tarif", "prix", "شهریه", "هزینه", "مبلغ")
            ):
                return False
            try:
                if Decimal(numeric_text(args["lesson_fee"])) not in numbers:
                    return False
            except ArithmeticError:
                return False
        if action["tool"] in {
            "payment",
            "charge",
            "report_receipt",
            "pay_invoice",
            "session_payment",
            "monthly_tuition",
            "add_plan",
        }:
            try:
                if Decimal(numeric_text(args.get("amount", ""))) not in amounts:
                    return False
            except ArithmeticError:
                return False
        if action["tool"] in {"finish_class", "schedule_class"}:
            value = args.get("actual_minutes" if action["tool"] == "finish_class" else "minutes")
            if value not in durations:
                return False
    return True
