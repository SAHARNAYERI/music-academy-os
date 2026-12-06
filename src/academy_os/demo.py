"""Explicit, isolated demonstration workspace. Never seeds a real academy."""

import calendar
from datetime import date, datetime, timedelta

from academy_os.business import Operations
from academy_os.models import Academy, Theme


def seed_demo(repo):
    if repo.academy() is not None:
        return
    repo.save(
        Academy(name="Harmony Music Academy"),
        Theme(
            primary="#608ce8",
            secondary="#102334",
            accent="#65dcca",
            transparency=36,
            glass=85,
            radius=18,
        ),
        "en",
    )
    ops = Operations(repo.db)
    teacher_ids = [
        ops.save_entity("teachers", dict(name=name, instrument=instrument))
        for name, instrument in (
            ("Sarah Kim", "Piano"),
            ("Daniel Ross", "Guitar"),
            ("Anna Martin", "Violin"),
        )
    ]
    room_ids = [
        ops.save_entity("rooms", dict(name=name, capacity=capacity))
        for name, capacity in (
            ("Piano Studio A", 2),
            ("Strings Studio", 4),
            ("Performance Room", 12),
        )
    ]
    students = (
        ("Emma Lee", "Piano", 0),
        ("Noah Kim", "Violin", 2),
        ("Liam Ross", "Guitar", 1),
        ("Sophia Chen", "Piano", 0),
        ("Ethan Park", "Violin", 2),
        ("Ava Martinez", "Guitar", 1),
    )
    now = date.today()
    for index, (name, instrument, teacher_index) in enumerate(students):
        student_id = ops.save_entity(
            "students",
            dict(
                name=name,
                instrument=instrument,
                level="Intermediate",
                teacher_id=teacher_ids[teacher_index],
                notes="Fictional demo profile.",
            ),
        )
        month = now.replace(day=1)
        for offset in range(6):
            occurred = month.replace(
                day=min(
                    3 + index,
                    now.day if offset == 0 else calendar.monthrange(month.year, month.month)[1],
                )
            ).isoformat()
            ops.add_transaction(
                student_id,
                "charge",
                36000,
                "EUR",
                occurred,
                reference=f"DEMO-TUITION-{index}-{offset}",
            )
            if not (index == 2 and offset == 0):
                ops.add_transaction(
                    student_id,
                    "payment",
                    36000 - offset * 1500,
                    "EUR",
                    occurred,
                    method="Demo transfer",
                    reference=f"DEMO-PAY-{index}-{offset}",
                )
            month = (month - timedelta(days=1)).replace(day=1)
        for day_offset in (-5, -4, -3, -1, 0, 7):
            start = datetime.combine(now + timedelta(days=day_offset), datetime.min.time()).replace(
                hour=9 + index
            )
            lesson_id = ops.save_lesson(
                dict(
                    student_id=student_id,
                    teacher_id=teacher_ids[teacher_index],
                    room_id=room_ids[index % 3],
                    starts=start.isoformat(),
                    ends=(start + timedelta(minutes=45)).isoformat(),
                    instrument=instrument,
                )
            )
            if day_offset < 0:
                ops.mark_attendance(
                    lesson_id, "absent" if index in (0, 2) and day_offset == -4 else "present"
                )
    from academy_os.billing import Billing

    billing = Billing(repo.db)
    plan = billing.add_plan("Piano Studio", 36000, "EUR", 1)
    emma = ops.entities("students", "Emma")[0]["id"]
    billing.enroll(emma, plan, now.isoformat())
    billing.generate(now.isoformat())
    billing.pay(billing.invoices(now.isoformat())[0]["id"], 12000, now.isoformat(), "Demo transfer")

    from academy_os.equipment import Equipment
    from academy_os.journey import SKILLS, Journey

    journey = Journey(repo.db)
    goal = journey.add_goal(
        emma,
        "Moonlight · phrasing and expression",
        180,
        (now - timedelta(days=6)).isoformat(),
        (now + timedelta(days=6)).isoformat(),
    )
    for i in range(6):
        journey.log(
            emma,
            (now - timedelta(days=i)).isoformat(),
            25 + i * 4,
            "Legato & dynamics",
            goal_id=goal,
        )
    journey.assess(
        emma,
        teacher_ids[0],
        (now - timedelta(days=21)).isoformat(),
        dict(zip(SKILLS, (2, 3, 2, 3, 2, 3), strict=True)),
        "Demo teacher assessment",
    )
    journey.assess(
        emma,
        teacher_ids[0],
        now.isoformat(),
        dict(zip(SKILLS, (4, 4, 5, 3, 3, 4), strict=True)),
        "Demo teacher assessment",
    )
    piece = journey.add_piece(emma, "Clair de lune", "Claude Debussy")
    journey.change_state("repertoire", piece, "ready")
    journey.add_piece(emma, "Moonlight Sonata", "Ludwig van Beethoven")
    equipment = Equipment(repo.db)
    piano = equipment.save_equipment(
        "Grand Piano · A",
        "Piano",
        room_id=room_ids[0],
        service_due=(now - timedelta(days=3)).isoformat(),
    )
    equipment.service(
        piano,
        (now - timedelta(days=90)).isoformat(),
        "Demo tuning",
        "Atelier technician",
        (now - timedelta(days=3)).isoformat(),
    )
    violin = equipment.save_equipment("Student Violin · 03", "Violin", "DEMO-V003")
    equipment.lend(
        violin,
        ops.entities("students", "Noah")[0]["id"],
        (now - timedelta(days=20)).isoformat(),
        (now - timedelta(days=2)).isoformat(),
    )
    equipment.save_equipment("Classical Guitar · 07", "Guitar", room_id=room_ids[1])
