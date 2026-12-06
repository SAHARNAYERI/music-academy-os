"""Versioned in-app guidance. Answers describe actual manager UI workflows."""

import re

GUIDES = {
    "assistant": (
        "assistant_page",
        "Academy Copilot",
        "Copilote de l’école",
        (
            "Ask about a student, today's classes, debtors or pending receipts. Request "
            "registration, classes by duration or class completion. Review proposed changes "
            "before confirming. Attach Excel/CSV files or paste a class list for bulk "
            "intake. Use New conversation to clear the current person and context."
        ),
        (
            "Interrogez un élève, les cours du jour, les débiteurs ou les virements à "
            "vérifier. Demandez une inscription, un cours par durée ou sa clôture. Vérifiez "
            "les modifications avant validation. Joignez un fichier Excel/CSV ou collez une "
            "liste. Nouvelle conversation efface le contexte courant."
        ),
    ),
    "students": (
        "students",
        "Student profiles",
        "Profils des élèves",
        (
            "Create a profile once with the name, contact details, instrument, lesson "
            "duration and fee. Open the profile to edit weekly days/times, review "
            "attendance, charges and receipts. Use the student's full name or ID when names "
            "are similar."
        ),
        (
            "Créez une fiche avec nom, coordonnées, instrument, durée et tarif. Ouvrez le "
            "profil pour modifier les jours et horaires hebdomadaires et vérifier "
            "présences, frais et paiements. Utilisez le nom complet ou l’identifiant en cas "
            "d’homonymie."
        ),
    ),
    "schedule": (
        "schedule",
        "Schedule and outcomes",
        "Planning et résultats",
        (
            "Use a recurring weekly rule for regular classes or add a one-time class with a "
            "start and duration. Check teacher/room availability. After class, confirm "
            "actual minutes and attendance before charging. Device time never confirms "
            "attendance. Academy settings supports separate daily opening periods and date "
            "overrides."
        ),
        (
            "Utilisez une règle hebdomadaire ou ajoutez un cours ponctuel avec début et "
            "durée. Vérifiez professeur et salle. Après le cours, confirmez durée et "
            "présence avant facturation. L’horloge ne valide pas les présences. Les "
            "paramètres gèrent des plages différentes par jour et des exceptions datées."
        ),
    ),
    "finance": (
        "manager_desk",
        "Receipts and settlement",
        "Encaissements et règlement",
        (
            "A reported transfer stays pending until the manager verifies actual receipt. "
            "Review it in Manager desk, then confirm and allocate to invoices/classes. "
            "Allocate existing receipts before recording more money. Unallocated money "
            "remains credit. A pending report does not reduce debt."
        ),
        (
            "Un virement signalé reste en attente jusqu’à vérification par le responsable. "
            "Vérifiez-le dans Bureau de gestion puis confirmez et affectez aux "
            "factures/cours. Affectez les encaissements existants avant d’en enregistrer "
            "d’autres. Un signalement non confirmé ne réduit pas la dette."
        ),
    ),
    "import": (
        "data_hub",
        "Bulk intake",
        "Import groupé",
        (
            "Open Import & backups or attach an Excel/CSV file to Copilot. Review detected "
            "columns, currency and row issues; correct mappings, inspect the preview, then "
            "confirm valid rows. Student fees must use the academy currency; do not merely "
            "relabel another currency. Unsupported or ambiguous formats need review."
        ),
        (
            "Ouvrez Import et sauvegardes ou joignez un Excel/CSV au copilote. Vérifiez "
            "colonnes, devise et lignes problématiques ; corrigez la correspondance puis "
            "validez les lignes correctes. Les tarifs utilisent la devise de l’école ; ne "
            "renommez pas une autre devise sans conversion."
        ),
    ),
    "backup": (
        "data_hub",
        "Backup and restore",
        "Sauvegarde et restauration",
        (
            "In Import & backups choose the backup destination and schedule. Create an on- "
            "demand backup before upgrading or restoring. Restore as owner and verify the "
            "academy before continuing. Keep a copy outside the computer. Factory reset is "
            "a separate explicit action, not a way to change your password."
        ),
        (
            "Dans Import et sauvegardes, choisissez dossier et fréquence. Créez une "
            "sauvegarde avant mise à jour ou restauration. Restaurez avec le compte "
            "propriétaire puis vérifiez l’école. Gardez une copie hors de l’ordinateur. La "
            "réinitialisation d’usine est une action distincte et explicite."
        ),
    ),
    "branding": (
        "brand",
        "Brand Studio",
        "Studio de marque",
        (
            "Choose a preset, then edit colors, font, background, logo and appearance in "
            "Brand Studio. Preview and save. Academy name/contact details are edited in "
            "Academy settings. New themes do not erase student or finance records."
        ),
        (
            "Choisissez un thème puis modifiez couleurs, police, fond, logo et apparence "
            "dans Studio de marque. Prévisualisez puis enregistrez. Nom et coordonnées de "
            "l’école se modifient dans Paramètres. Les thèmes n’effacent pas élèves ou "
            "comptes."
        ),
    ),
    "license": (
        "license",
        "Subscription and activation",
        "Abonnement et activation",
        (
            "Apply a discount code to the order, save an activation request and obtain the "
            "publisher's signed license. Import that license to activate. A discount alone "
            "does not add days. Renewal licenses can be bound to one academy and fixed "
            "expiry dates; reusing one does not add time."
        ),
        (
            "Appliquez le code de réduction, enregistrez une demande et obtenez la licence "
            "signée de l’éditeur. Importez-la pour activer. Une réduction seule n’ajoute "
            "pas de jours. Les renouvellements peuvent être liés à une école et à des dates "
            "fixes ; réutiliser une licence n’ajoute pas de durée."
        ),
    ),
}


def app_help(topic="assistant", language="en"):
    if topic not in GUIDES or language not in {"en", "fr"}:
        raise ValueError("action_invalid")
    route, en_title, fr_title, en_text, fr_text = GUIDES[topic]
    return dict(
        topic=topic,
        page=route,
        title=fr_title if language == "fr" else en_title,
        body=fr_text if language == "fr" else en_text,
    )


def help_request(prompt):
    source = prompt.casefold().strip(" ?؟!.")
    if source in {
        "help",
        "what can you do",
        "how can you help",
        "aide",
        "que peux-tu faire",
        "چی کار میتونی بکنی",
        "چه کارهایی میتونی بکنی",
        "راهنما",
    }:
        return "assistant"
    if not re.match(
        r"^(?:how do i\b|how to\b|comment (?:puis-je|faire|ajouter|importer|sauvegarder)|"
        r"چطور\b|چجوری\b|نحوه\b)",
        source,
    ):
        return None
    for topic, words in {
        "import": ("import", "excel", "csv", "اکسل", "ایمپورت", "ورود گروهی"),
        "backup": ("backup", "restore", "sauvegard", "restaur", "پشتیبان", "بکاپ"),
        "license": (
            "license",
            "subscription",
            "discount",
            "licence",
            "abonnement",
            "اشتراک",
            "تخفیف",
        ),
        "branding": (
            "background",
            "theme",
            "logo",
            "font",
            "thème",
            "پس زمینه",
            "پس‌زمینه",
            "لوگو",
            "فونت",
        ),
        "finance": (
            "payment",
            "transfer",
            "receipt",
            "paiement",
            "virement",
            "پرداخت",
            "واریز",
            "تسویه",
        ),
        "schedule": ("class", "schedule", "cours", "کلاس", "جلسه"),
        "students": ("student", "élève", "شاگرد", "هنرجو"),
    }.items():
        if any(word in source for word in words):
            return topic
    return "assistant"
