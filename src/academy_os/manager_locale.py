"""EN/FR vocabulary for the manager-only working-hours and receipt desk."""

MESSAGES = {
    "mgr_general_hours": ("Use general hours", "Utiliser les horaires généraux"),
    "mgr_remove_date": ("Remove special date", "Supprimer la date particulière"),
    "manager_desk": ("Manager desk", "Bureau de gestion"),
    "mgr_payments": ("Receive & confirm payments", "Recevoir et confirmer les paiements"),
    "mgr_hours": ("Hours for each weekday", "Horaires par jour de semaine"),
    "mgr_hours_help": (
        "Set each day separately, including short Saturdays and an optional midday break. "
        "Existing classes are preserved; suggestions flag classes outside the new hours.",
        "Réglez chaque jour, y compris le samedi court et une pause facultative. "
        "Les cours existants sont conservés ; les suggestions signalent les conflits horaires.",
    ),
    "mgr_hours_summary": (
        "Configured day hours override general hours. After editing days, save Academy settings.",
        "Les horaires par jour remplacent les horaires généraux. "
        "Enregistrez ensuite les paramètres.",
    ),
    "mgr_second": ("Second opening period", "Deuxième plage d’ouverture"),
    "mgr_date_hours": ("Special dates", "Dates particulières"),
    "mgr_open": ("Open", "Ouvert"),
    "mgr_closed": ("Closed", "Fermé"),
    "mgr_receipt_pending": ("Pending confirmation", "À confirmer"),
    "mgr_receipt_confirmed": ("Received and confirmed", "Reçu et confirmé"),
    "mgr_receipt_rejected": ("Rejected", "Refusé"),
    "mgr_receipt_reviewed": (
        "This report was already reviewed. Correct a confirmed payment from its ledger history.",
        "Ce signalement a déjà été traité. Corrigez le paiement confirmé dans son historique.",
    ),
    "mgr_receipt_help": (
        "A pending report is not received money and does not settle a balance. "
        "Confirm only after checking the actual amount received. This is your manual "
        "confirmation, not automatic verification by a bank.",
        "Un signalement en attente ne solde pas le compte. Confirmez après avoir vérifié "
        "le montant reçu. Il s’agit de votre confirmation, pas d’une vérification bancaire.",
    ),
    "mgr_new_report": ("Record a payment to review", "Noter un paiement à vérifier"),
    "mgr_confirm": ("Confirm received money", "Confirmer la réception"),
    "mgr_reject": ("Reject report", "Refuser le signalement"),
    "mgr_allocate": (
        "Apply received money to oldest unpaid invoices and classes",
        "Affecter le paiement aux factures et cours impayés les plus anciens",
    ),
    "mgr_review": ("Review the allocation before confirming", "Vérifiez les affectations"),
    "mgr_credit": ("Unallocated receipt amount", "Paiement non affecté"),
    "mgr_account_credit": ("Account credit", "Crédit du compte"),
    "mgr_net_due": ("Net amount to collect", "Montant net à encaisser"),
    "mgr_existing_credit": ("Allocate an existing receipt", "Affecter un paiement existant"),
    "mgr_check": ("I have checked this amount was actually received", "J’ai vérifié la réception"),
    "mgr_no_targets": (
        "No unpaid invoice or reviewed class to allocate. The receipt remains unallocated; "
        "it still reduces the net account balance.",
        "Aucune facture ou cours impayé. Le paiement reste non affecté, "
        "mais réduit le solde net du compte.",
    ),
    "mgr_target": ("Invoice / class", "Facture / cours"),
    "mgr_debt_help": (
        "Net amount is recorded charges minus confirmed receipts. Pending reports are separate. "
        "Missing tuition charges cannot be inferred from a timetable.",
        "Le montant net est calculé avec les charges et paiements confirmés. "
        "Les signalements restent séparés. Un horaire seul ne crée pas de dette.",
    ),
    "allocation_invalid": (
        "Allocation exceeds the receipt or does not match the student/currency.",
        "Affectation excessive ou élève/devise incompatible.",
    ),
}
