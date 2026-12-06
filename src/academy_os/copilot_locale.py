"""Operations Copilot vocabulary, English and French."""

MESSAGES = {
    "copilot_results": ("Workspace answer", "Réponse de l’espace"),
    "copilot_query_asof": (
        "Balances as of {last}, using all valid entries through that date.",
        "Soldes au {last}, selon toutes les écritures valides jusqu’à cette date.",
    ),
    "copilot_query_allthrough": (
        "All recorded dates through {last}. Double-click a student to open their profile.",
        "Toutes les dates jusqu’au {last}. Double-cliquez sur un élève pour ouvrir son profil.",
    ),
    "copilot_exact_details": ("Show exact record changes", "Afficher les modifications exactes"),
    "plan_ready": (
        "Review the steps. Exact record details are available below.",
        "Vérifiez les étapes. Les modifications exactes sont accessibles ci-dessous.",
    ),
    "tool_app_help": ("Built-in workflow guide", "Guide des procédures intégré"),
    "arg_topic": ("Guide topic", "Sujet du guide"),
    "academy_rules": ("Follow academy rules", "Suivre les règles de l’école"),
    "yes": ("Yes", "Oui"),
    "no": ("No", "Non"),
    "copilot_fix_prompt": (
        "Nothing was changed. Correct the detail and send your request again.",
        "Aucune modification effectuée. Corrigez le détail et renvoyez la demande.",
    ),
    "copilot_title": ("Your operations partner", "Votre partenaire de gestion"),
    "copilot_subtitle": (
        "Ask naturally. Review the details. Run with confidence.",
        "Demandez simplement. Vérifiez les détails. Validez les actions.",
    ),
    "copilot_new_chat": ("New conversation", "Nouvelle conversation"),
    "copilot_context_ready": (
        "Local records · {students} students · {matches} relevant profiles",
        "Données locales · {students} élèves · {matches} profils pertinents",
    ),
    "copilot_direct": (
        "Direct database answer · no model generation",
        "Réponse directe des données · sans génération",
    ),
    "copilot_prepared": (
        "{count} actions prepared · approval required",
        "{count} actions préparées · validation requise",
    ),
    "copilot_query_count": (
        "{count} records · showing {shown}",
        "{count} résultats · {shown} affichés",
    ),
    "copilot_query_basis": (
        "Source: local records · {first} → {last}. Double-click a student to open their profile.",
        "Source : données locales · {first} → {last}. "
        "Double-cliquez sur un élève pour ouvrir son profil.",
    ),
    "copilot_query_debtors": ("Outstanding student balances", "Soldes élèves à recevoir"),
    "copilot_query_credits": ("Available student credits", "Crédits disponibles des élèves"),
    "copilot_query_receipts": ("Pending payment reports", "Paiements signalés à vérifier"),
    "copilot_query_absences": ("Absences and cancelled classes", "Absences et cours annulés"),
    "copilot_query_unreviewed": ("Classes awaiting an outcome", "Cours en attente de résultat"),
    "copilot_query_students": ("Student directory", "Répertoire des élèves"),
    "shortcut_debtors": ("Who owes?", "Qui doit payer ?"),
    "shortcut_debtors_prompt": ("Show debtors", "Afficher les débiteurs"),
    "shortcut_receipts": ("Pending receipts", "Virements à vérifier"),
    "shortcut_receipts_prompt": ("Show pending receipts", "Afficher les virements à vérifier"),
    "tool_manager_query": ("Explore manager records", "Explorer les données de gestion"),
    "tool_schedule_class": ("Schedule a class by duration", "Planifier un cours par durée"),
    "tool_finish_class": ("Finish / correct a class", "Terminer / corriger un cours"),
    "tool_report_receipt": ("Report an unverified transfer", "Signaler un virement à vérifier"),
    "tool_confirm_receipt": ("Confirm a received transfer", "Confirmer un virement reçu"),
    "tool_reject_receipt": ("Reject a payment report", "Rejeter un paiement signalé"),
    "arg_report_id": ("Payment report", "Paiement signalé"),
    "arg_attendance_state": ("Attendance outcome", "Présence constatée"),
    "arg_bill": ("Charge this class", "Facturer ce cours"),
    "arg_overtime": ("Include overtime", "Inclure le dépassement"),
    "arg_allocate": ("Allocate received money", "Affecter le montant reçu"),
    "arg_minimum": ("Minimum amount", "Montant minimum"),
    "arg_limit": ("Maximum rows", "Nombre maximal de lignes"),
    "copilot_reference_invalid": (
        "A step refers to an incompatible or missing earlier creation. Prepare the plan again.",
        "Une étape dépend d’une création antérieure absente ou incompatible. "
        "Préparez à nouveau le plan.",
    ),
    "lesson_future": (
        "This class has not started yet. Check its date before recording an outcome.",
        "Ce cours n’a pas encore commencé. Vérifiez sa date avant de saisir un résultat.",
    ),
}
