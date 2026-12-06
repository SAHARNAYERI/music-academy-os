"""Inventory with exclusive loans and an explicit maintenance history."""

from academy_os.journey import Journey, valid_date

SCHEMA = (
    """CREATE TABLE equipment(id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT NOT NULL
    DEFAULT '', serial TEXT NOT NULL DEFAULT '', room_id INTEGER REFERENCES rooms(id),
    condition TEXT NOT NULL DEFAULT 'ready' CHECK(condition IN('ready','maintenance','retired')),
    service_due TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE equipment_loans(id INTEGER PRIMARY KEY, equipment_id INTEGER NOT NULL
    REFERENCES equipment(id), student_id INTEGER NOT NULL REFERENCES students(id), starts TEXT NOT
    NULL, due TEXT NOT NULL, returned TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
    CHECK(due>=starts), CHECK(returned='' OR returned>=starts))""",
    "CREATE UNIQUE INDEX equipment_active_loan ON equipment_loans(equipment_id) WHERE returned=''",
    """CREATE TABLE equipment_services(id INTEGER PRIMARY KEY, equipment_id INTEGER NOT NULL
    REFERENCES equipment(id), occurred TEXT NOT NULL, provider TEXT NOT NULL DEFAULT '',
    details TEXT NOT NULL, next_due TEXT NOT NULL DEFAULT '')""",
)


class Equipment(Journey):
    def inventory(self):
        return self.rows(
            "SELECT e.*,r.name AS room,s.name AS borrower,l.id AS loan_id,l.due AS loan_due "
            "FROM equipment e LEFT JOIN rooms r ON r.id=e.room_id LEFT JOIN equipment_loans l "
            "ON l.equipment_id=e.id AND l.returned='' LEFT JOIN students s ON s.id=l.student_id "
            "ORDER BY e.name COLLATE NOCASE,e.id"
        )

    def save_equipment(
        self,
        name,
        category="",
        serial="",
        room_id=None,
        condition="ready",
        service_due="",
        notes="",
        record_id=None,
    ):
        if not name.strip():
            raise ValueError("person_name_required")
        if condition not in ("ready", "maintenance", "retired"):
            raise ValueError("value_invalid")
        if service_due:
            valid_date(service_due)
        if room_id is not None:
            self.active("rooms", room_id)
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            values = (
                name.strip(),
                category.strip(),
                serial.strip(),
                room_id,
                condition,
                service_due,
                notes,
            )
            if record_id is None:
                return self.db.connection.execute(
                    "INSERT INTO equipment(name,category,serial,room_id,"
                    "condition,service_due,notes) VALUES(?,?,?,?,?,?,?)",
                    values,
                ).lastrowid
            if condition != "ready" and self.rows(
                "SELECT id FROM equipment_loans WHERE equipment_id=? AND returned=''", (record_id,)
            ):
                raise ValueError("equipment_unavailable")
            cursor = self.db.connection.execute(
                "UPDATE equipment SET name=?,category=?,serial=?,room_id=?,"
                "condition=?,service_due=?,notes=? WHERE id=?",
                (*values, record_id),
            )
            if not cursor.rowcount:
                raise ValueError("record_missing")
            return record_id

    def lend(self, equipment_id, student_id, starts, due, notes=""):
        self.active("students", student_id)
        if valid_date(due) < valid_date(starts):
            raise ValueError("date_invalid")
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            items = self.rows("SELECT * FROM equipment WHERE id=?", (equipment_id,))
            if not items:
                raise ValueError("record_missing")
            if items[0]["condition"] != "ready" or self.rows(
                "SELECT id FROM equipment_loans WHERE equipment_id=? AND returned=''",
                (equipment_id,),
            ):
                raise ValueError("equipment_unavailable")
            return self.db.connection.execute(
                "INSERT INTO equipment_loans(equipment_id,student_id,"
                "starts,due,notes) VALUES(?,?,?,?,?)",
                (equipment_id, student_id, starts, due, notes),
            ).lastrowid

    def return_loan(self, loan_id, occurred):
        valid_date(occurred)
        with self.db.connection:
            cursor = self.db.connection.execute(
                "UPDATE equipment_loans SET returned=? WHERE id=? AND returned='' AND starts<=?",
                (occurred, loan_id, occurred),
            )
            if not cursor.rowcount:
                raise ValueError("record_missing")

    def service(self, equipment_id, occurred, details, provider="", next_due=""):
        valid_date(occurred)
        if next_due and valid_date(next_due) < valid_date(occurred):
            raise ValueError("date_invalid")
        if not details.strip():
            raise ValueError("person_name_required")
        with self.db.connection:
            self.db.connection.execute("BEGIN IMMEDIATE")
            items = self.rows("SELECT * FROM equipment WHERE id=?", (equipment_id,))
            if not items:
                raise ValueError("record_missing")
            if items[0]["condition"] == "retired" or self.rows(
                "SELECT id FROM equipment_loans WHERE equipment_id=? AND returned=''",
                (equipment_id,),
            ):
                raise ValueError("equipment_unavailable")
            service_id = self.db.connection.execute(
                "INSERT INTO equipment_services(equipment_id,occurred,"
                "provider,details,next_due) VALUES(?,?,?,?,?)",
                (equipment_id, occurred, provider.strip(), details.strip(), next_due),
            ).lastrowid
            self.db.connection.execute(
                "UPDATE equipment SET condition='ready',service_due=? WHERE id=?",
                (next_due, equipment_id),
            )
            return service_id

    def loans(self):
        return self.rows(
            "SELECT l.*,e.name AS equipment,s.name AS student FROM equipment_loans l "
            "JOIN equipment e ON e.id=l.equipment_id JOIN students s ON s.id=l.student_id "
            "ORDER BY l.id DESC"
        )

    def services(self):
        return self.rows(
            "SELECT v.*,e.name AS equipment FROM equipment_services v JOIN equipment e "
            "ON e.id=v.equipment_id ORDER BY v.occurred DESC,v.id DESC"
        )
