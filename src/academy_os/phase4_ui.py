import json
from pathlib import Path

from PySide6.QtCore import QDate
from PySide6.QtWidgets import (
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QMessageBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from academy_os.billing import Billing
from academy_os.business import minor_amount
from academy_os.licensing import LicenseManager
from academy_os.operations_ui import action, card, fill_table, money, safe, table, text, today


class BillingDialog(QDialog):
    def __init__(self, billing, academy, tr, enroll=False, parent=None):
        super().__init__(parent)
        self.billing, self.academy, self.tr, self.enrollment = billing, academy, tr, enroll
        self.setWindowTitle(tr("enroll" if enroll else "add_plan"))
        self.resize(510, 330)
        form = QFormLayout(self)
        if enroll:
            self.student = QComboBox()
            for record in billing.entities("students"):
                self.student.addItem(record["name"], record["id"])
            self.plan = QComboBox()
            for record in billing.plans():
                if record["active"]:
                    self.plan.addItem(record["name"], record["id"])
            self.date = QDateEdit(QDate.fromString(today(academy), "yyyy-MM-dd"))
            self.date.setCalendarPopup(True)
            self.date.setDisplayFormat("yyyy-MM-dd")
            for key, widget in (
                ("student_id", self.student),
                ("plan", self.plan),
                ("start", self.date),
            ):
                form.addRow(tr(key), widget)
        else:
            self.name, self.amount = QLineEdit(), QLineEdit()
            self.interval = QComboBox()
            for key, months in (("monthly", 1), ("quarterly", 3), ("yearly", 12)):
                self.interval.addItem(tr(key), months)
            form.addRow(tr("person_name"), self.name)
            form.addRow(tr("amount") + " · " + academy.currency, self.amount)
            form.addRow(tr("interval"), self.interval)
        buttons = QDialogButtonBox()
        buttons.addButton(tr("save"), QDialogButtonBox.AcceptRole)
        buttons.addButton(tr("cancel"), QDialogButtonBox.RejectRole)
        buttons.accepted.connect(self.save)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def save(self):
        def commit():
            if self.enrollment:
                if self.student.currentData() is None or self.plan.currentData() is None:
                    raise ValueError("record_missing")
                self.billing.enroll(
                    self.student.currentData(),
                    self.plan.currentData(),
                    self.date.date().toString("yyyy-MM-dd"),
                )
            else:
                self.billing.add_plan(
                    self.name.text(),
                    minor_amount(self.amount.text(), self.academy.currency),
                    self.academy.currency,
                    self.interval.currentData(),
                )

        if safe(self, self.tr, commit):
            self.accept()


class BillingPage(QWidget):
    def __init__(self, repository, academy, tr, changed):
        super().__init__()
        self.billing, self.academy, self.tr, self.changed = (
            Billing(repository.db),
            academy,
            tr,
            changed,
        )
        self.repository = repository
        layout = QVBoxLayout(self)
        layout.addWidget(text(tr("billing_help"), "", True))
        buttons = QHBoxLayout()
        for key, callback in (
            ("add_plan", lambda: self.add(False)),
            ("enroll", lambda: self.add(True)),
            ("generate", self.generate),
            ("pay_invoice", self.pay),
            ("cancel_enrollment", self.cancel),
            ("export_invoice", self.export),
        ):
            buttons.addWidget(action(tr(key), callback, key in ("add_plan", "generate")))
        layout.addLayout(buttons)
        self.tabs = QTabWidget()
        self.invoices = table(
            [
                tr("reference"),
                tr("student_id"),
                tr("plan"),
                tr("due"),
                tr("amount"),
                tr("remaining"),
                tr("status"),
            ]
        )
        self.enrollments = table([tr("student_id"), tr("plan"), tr("next_due"), tr("status")])
        self.plans = table([tr("plan"), tr("amount"), tr("interval")])
        for key, widget in (
            ("invoices", self.invoices),
            ("enrollments", self.enrollments),
            ("plans", self.plans),
        ):
            self.tabs.addTab(widget, tr(key))
        layout.addWidget(self.tabs)
        self.refresh()

    def refresh(self):
        tr = self.tr
        self.invoice_rows = self.billing.invoices(today(self.academy))
        fill_table(
            self.invoices,
            [
                (
                    f"INV-{r['id']:05}",
                    r["student"],
                    r["plan"],
                    r["due"],
                    money(r["amount"], r["currency"], tr),
                    money(r["remaining"], r["currency"], tr),
                    tr(r["state"]),
                )
                for r in self.invoice_rows
            ],
        )
        self.enrollment_rows = self.billing.enrollments()
        from academy_os.followup_ui import bind_student_table

        bind_student_table(
            self.invoices,
            self.invoice_rows,
            1,
            self.billing,
            self.academy,
            tr,
            self.changed,
            finance=True,
        )
        fill_table(
            self.enrollments,
            [
                (
                    r["student"],
                    r["plan"],
                    r["next_due"],
                    tr("active_status" if r["status"] == "active" else "cancelled"),
                )
                for r in self.enrollment_rows
            ],
        )
        fill_table(
            self.plans,
            [
                (
                    r["name"],
                    money(r["amount"], r["currency"], tr),
                    tr({1: "monthly", 3: "quarterly", 12: "yearly"}[r["interval_months"]]),
                )
                for r in self.billing.plans()
            ],
        )
        bind_student_table(
            self.enrollments,
            self.enrollment_rows,
            0,
            self.billing,
            self.academy,
            tr,
            self.changed,
            finance=True,
        )

    def add(self, enroll):
        if (
            BillingDialog(self.billing, self.academy, self.tr, enroll, self).exec()
            == QDialog.Accepted
        ):
            self.changed()

    def generate(self):
        def commit():
            count = self.billing.generate(today(self.academy))
            self.changed()
            QMessageBox.information(self, self.tr("generated"), str(count))

        safe(self, self.tr, commit)

    def pay(self):
        index = self.invoices.currentRow()
        if self.tabs.currentIndex() != 0 or not 0 <= index < len(self.invoice_rows):
            return
        invoice = self.invoice_rows[index]
        amount, ok = QInputDialog.getText(
            self, self.tr("pay_invoice"), self.tr("amount") + " · " + invoice["currency"]
        )
        if ok and safe(
            self,
            self.tr,
            lambda: self.billing.pay(
                invoice["id"], minor_amount(amount, invoice["currency"]), today(self.academy)
            ),
        ):
            self.changed()

    def cancel(self):
        index = self.enrollments.currentRow()
        if self.tabs.currentIndex() != 1 or not 0 <= index < len(self.enrollment_rows):
            return
        if (
            QMessageBox.question(self, self.tr("confirm"), self.tr("cancel_enrollment"))
            == QMessageBox.Yes
        ):
            self.billing.cancel(self.enrollment_rows[index]["id"])
            self.changed()

    def export(self):
        from academy_os.invoice_export import export_invoice

        index = self.invoices.currentRow()
        if self.tabs.currentIndex() != 0 or not 0 <= index < len(self.invoice_rows):
            return
        invoice = self.invoice_rows[index]
        path, _ = QFileDialog.getSaveFileName(
            self, self.tr("export_invoice"), f"INV-{invoice['id']:05}.pdf", "PDF (*.pdf)"
        )
        if path:
            safe(
                self,
                self.tr,
                lambda: export_invoice(
                    self.academy, self.repository.theme(), invoice, self.tr, path
                ),
            )


class LicensePage(QWidget):
    def __init__(self, repository, academy, tr, changed=None):
        super().__init__()
        self.changed = changed
        self.manager, self.academy, self.tr = LicenseManager(repository), academy, tr
        self.coupon_request = None
        self.months = 1
        # Keep checkout readable on 768px laptops; its host provides vertical scrolling.
        self.setMinimumHeight(960)
        self.layout = QVBoxLayout(self)
        hero, body = card()
        hero.setObjectName("heroGlass")
        body.addWidget(text(tr("checkout_title"), "title"))
        body.addWidget(text(tr("checkout_subtitle"), "", True))
        self.state = text("", "section", True)
        body.addWidget(self.state)
        self.layout.addWidget(hero)
        self.layout.addWidget(text(tr("checkout_duration"), "section"))
        periods = QHBoxLayout()
        self.period_buttons = {}
        for months in (1, 3, 6, 12):
            title = (
                tr("checkout_one_month")
                if months == 1
                else tr("checkout_year")
                if months == 12
                else str(months) + " " + tr("checkout_months")
            )
            button = action(
                title + "\n$" + str(35 * months) + " USD",
                lambda checked=False, m=months: self.select_period(m),
            )
            button.setCheckable(True)
            button.setChecked(months == 1)
            self.period_buttons[months] = button
            periods.addWidget(button)
        self.layout.addLayout(periods)
        row = QHBoxLayout()
        membership, content = card("Signature")
        content.addWidget(text(tr("checkout_monthly"), "value", True))
        for key in ("students", "schedule", "finance", "assistant_page", "brand", "data_hub"):
            content.addWidget(text("✓  " + tr(key), "section"))
        content.addStretch()
        row.addWidget(membership, 1)
        order, content = card(tr("checkout_summary"))
        self.subtotal = text("", "section")
        self.discount = text("", "", True)
        self.total = text("", "value")
        content.addWidget(self.subtotal)
        content.addWidget(self.discount)
        content.addWidget(text(tr("checkout_total"), "eyebrow"))
        content.addWidget(self.total)
        content.addWidget(text(tr("checkout_coupon"), "section"))
        coupon_row = QHBoxLayout()
        self.code = QLineEdit()
        self.code.setMinimumHeight(42)
        self.code.setPlaceholderText(tr("checkout_coupon"))
        self.code.setMaxLength(12000)
        self.code.textEdited.connect(self.clear_coupon)
        coupon_row.addWidget(self.code, 1)
        coupon_row.addWidget(action(tr("checkout_apply"), self.gift))
        content.addLayout(coupon_row)
        self.coupon_note = text("", "", True)
        content.addWidget(self.coupon_note)
        content.addWidget(action(tr("checkout_continue"), self.order, True))
        content.addWidget(text(tr("checkout_offline"), "", True))
        content.addWidget(action(tr("checkout_import"), self.activate))
        content.addWidget(action(tr("activation_paste"), self.paste_activation))
        row.addWidget(order, 1)
        self.layout.addLayout(row)
        self.layout.addWidget(action(tr("checkout_details"), self.details))
        self.layout.addStretch()
        self.update_quote()
        self.refresh()

    def select_period(self, months):
        self.months = months
        if self.coupon_request and self.coupon_request["months"] != months:
            self.clear_coupon()
        for value, button in self.period_buttons.items():
            button.setChecked(value == months)
        self.update_quote()

    def clear_coupon(self, *args):
        self.coupon_request = None
        self.coupon_note.setText("")
        self.update_quote()

    def update_quote(self):
        from academy_os.checkout import quote

        value = quote(self.months, self.coupon_request)
        self.subtotal.setText(
            self.tr("checkout_subtotal") + " · $" + str(value.subtotal_minor // 100)
        )
        self.discount.setText(
            self.tr("checkout_discount") + " · −$" + str(value.discount_minor // 100)
        )
        self.total.setText("$" + str(value.total_minor // 100))

    def gift(self):
        from academy_os.accounts import Accounts
        from academy_os.checkout import coupon

        def prepare():
            Accounts(self.manager.repo.db).require_owner()
            from academy_os.activation_code import PREFIX, decode

            if self.code.text().strip().startswith(PREFIX):
                self.manager.activate(decode(self.code.text()), today(self.academy))
                self.clear_coupon()
                self.refresh()
                self.coupon_note.setText(self.tr("activation_success"))
                if self.changed:
                    self.changed()
                return
            catalog = json.loads(
                (Path(__file__).parent / "assets/gift-codes.json").read_text(encoding="utf-8")
            )
            document = coupon(self.code.text(), self.manager.academy_id(), catalog)
            self.select_period(document["months"])
            self.coupon_request = document
            self.update_quote()
            self.coupon_note.setText(self.tr("activation_discount"))

        safe(self, self.tr, prepare)

    def order(self):
        from academy_os.accounts import Accounts
        from academy_os.checkout import quote

        def prepare():
            Accounts(self.manager.repo.db).require_owner()
            if self.coupon_request:
                document = self.coupon_request
                filename, filefilter = "activation.academyrequest", "Activation (*.academyrequest)"
            else:
                value = quote(self.months)
                document = dict(
                    format="academy-order-request",
                    version=1,
                    academy_id=self.manager.academy_id(),
                    academy_name=self.academy.name,
                    months=value.months,
                    currency=value.currency,
                    amount_minor=value.total_minor,
                    monthly_minor=3500,
                )
                filename, filefilter = "membership.academyorder", "Order (*.academyorder)"
            path, _ = QFileDialog.getSaveFileName(
                self, self.tr("checkout_continue"), filename, filefilter
            )
            if path:
                Path(path).write_text(
                    json.dumps(document, indent=2, ensure_ascii=False), encoding="utf-8"
                )
                QMessageBox.information(
                    self,
                    self.tr("checkout_order_saved"),
                    self.tr("checkout_pending" if self.coupon_request else "checkout_no_provider"),
                )

        safe(self, self.tr, prepare)

    def details(self):
        dialog = QDialog(self)
        dialog.setWindowTitle(self.tr("checkout_details"))
        layout = QVBoxLayout(dialog)
        layout.addWidget(text(self.tr("academy_id"), "eyebrow"))
        identifier = QLineEdit(self.manager.academy_id())
        identifier.setReadOnly(True)
        layout.addWidget(identifier)
        layout.addWidget(text(self.tr("checkout_offline"), "", True))
        layout.addWidget(action(self.tr("cancel"), dialog.accept))
        dialog.exec()

    def refresh(self):
        status = self.manager.status(today(self.academy))
        key = "license_development" if status["state"] == "development" else status["state"]
        value = self.tr(key)
        if status["state"] == "licensed":
            value += " · " + status["plan"] + " · " + self.tr("expires") + " " + status["expires"]
            value += " · " + self.tr("days_remaining") + ": " + str(status["days"])
        if status["state"] == "trial":
            value += " · " + self.tr("trial_days") + ": " + str(status["days"])
        self.state.setText(value)

    def activate(self):
        path, _ = QFileDialog.getOpenFileName(
            self, self.tr("activate_license"), "", "License (*.academylicense)"
        )
        if not path:
            return

        def commit():
            if Path(path).stat().st_size > 64000:
                raise ValueError("license_invalid")
            try:
                document = json.loads(Path(path).read_text(encoding="utf-8"))
            except (ValueError, UnicodeError) as exc:
                raise ValueError("license_invalid") from exc
            self.manager.activate(document, today(self.academy))
            self.refresh()
            if self.changed:
                self.changed()

        safe(self, self.tr, commit)

    def paste_activation(self):
        from PySide6.QtWidgets import QInputDialog

        from academy_os.activation_code import decode

        value, accepted = QInputDialog.getText(self, self.tr("activation_paste"), "ACADEMY1…")
        if not accepted:
            return

        def commit():
            self.manager.activate(decode(value), today(self.academy))
            self.refresh()
            self.coupon_note.setText(self.tr("activation_success"))
            if self.changed:
                self.changed()

        safe(self, self.tr, commit)
