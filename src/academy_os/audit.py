"""Transactional local change journal. Not an external or tamper-proof audit service."""

import json

TABLES = (
    "decision_preferences",
    "receipt_reports",
    "recurring_exclusions",
    "class_state",
    "trash_items",
    "lesson_reviews",
    "lesson_payments",
    "month_checklists",
    "weekly_rules",
    "weekly_occurrences",
    "students",
    "teachers",
    "rooms",
    "lessons",
    "attendance",
    "ledger",
    "tuition_plans",
    "enrollments",
    "invoices",
    "allocations",
    "practice_goals",
    "practice_sessions",
    "assessments",
    "repertoire",
    "equipment",
    "equipment_loans",
    "equipment_services",
    "academy",
    "theme",
    "settings",
)


def install(connection):
    connection.execute("""CREATE TABLE audit_events(id INTEGER PRIMARY KEY, occurred TEXT NOT NULL
        DEFAULT(strftime('%Y-%m-%dT%H:%M:%fZ','now')), entity TEXT NOT NULL, record_id TEXT NOT
        NULL,
        operation TEXT NOT NULL, before_json TEXT, after_json TEXT,
        actor TEXT NOT NULL DEFAULT '')""")
    install_triggers(connection)
    for operation in ("UPDATE", "DELETE"):
        connection.execute(
            f"CREATE TRIGGER audit_no_{operation.lower()} BEFORE {operation} "
            "ON audit_events BEGIN SELECT RAISE(ABORT,'audit_append_only'); END"
        )
    connection.execute(
        "INSERT INTO audit_events(entity,record_id,operation,after_json) "
        "VALUES('system','0','BASELINE',?)",
        (
            json.dumps(
                {"note": "Journal starts at schema v6; older changes are not reconstructed."}
            ),
        ),
    )


def install_triggers(connection):
    for table in TABLES:
        for op in ("insert", "update", "delete"):
            connection.execute(f"DROP TRIGGER IF EXISTS audit_{table}_{op}")
        columns = [r[1] for r in connection.execute(f"PRAGMA table_info({table})")]
        if not columns:
            continue
        pk = (
            "key"
            if table == "settings"
            else "lesson_id"
            if table in {"attendance", "lesson_reviews", "month_checklists", "class_state"}
            else "payment_id"
            if table in {"allocations", "lesson_payments"}
            else "id"
        )
        for operation in ("INSERT", "UPDATE", "DELETE"):

            def payload(prefix, columns=columns):
                return "json_object(" + ",".join(f"'{c}',{prefix}.{c}" for c in columns) + ")"

            before = "NULL" if operation == "INSERT" else payload("OLD")
            after = "NULL" if operation == "DELETE" else payload("NEW")
            prefix = "OLD" if operation == "DELETE" else "NEW"
            connection.execute(f"""CREATE TRIGGER audit_{table}_{operation.lower()}
                AFTER {operation} ON {table} BEGIN
                INSERT INTO audit_events(entity,record_id,operation,before_json,after_json,actor)
                VALUES('{table}',CAST({prefix}.{pk} AS TEXT),'{operation}',
                {before},{after},current_actor());
        END""")
