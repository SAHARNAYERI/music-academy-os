MESSAGES = {
    "action_duplicate": (
        "This plan contains duplicate actions. Prepare it again with distinct "
        "references or counts.",
        "Ce plan contient des actions en double. Précisez les références ou les quantités.",
    ),
    "age": ("Age", "Âge"),
    "starts_in": ("Starts in", "Commence dans"),
    "tool_delete_entity": ("Delete unused profile", "Supprimer un profil inutilisé"),
    "table": ("Profile type", "Type de profil"),
    "entity_id": ("Profile ID", "Identifiant du profil"),
    "delete_profile": ("Delete unused profile", "Supprimer un profil inutilisé"),
    "delete_help": (
        "Delete this profile? Linked sessions or financial records prevent deletion. "
        "Use Archive for a profile with history. The audit history is retained.",
        "Supprimer ce profil ? Les cours ou écritures associés empêchent la suppression. "
        "Archivez un profil avec un historique. Le journal d’audit est conservé.",
    ),
    "linked_record": (
        "This profile has linked records. Archive it to preserve its history.",
        "Ce profil possède des éléments associés. Archivez-le pour conserver son historique.",
    ),
    "tool_purchase_sessions": ("Add sessions & fee", "Ajouter séances et tarif"),
    "fee": ("Price per session", "Prix par séance"),
    "fee_currency": ("Lesson fee currency · ISO code", "Devise du tarif · code ISO"),
    "correct_help": (
        "The old entry is voided and a corrected entry is saved. Invoice allocations "
        "to the old payment must be reviewed and allocated again.",
        "L’ancienne écriture est annulée et une écriture corrigée est enregistrée. "
        "Les affectations aux factures doivent être vérifiées et réaffectées.",
    ),
    "quick_package": (
        "Add sessions & fee",
        "Ajouter séances et tarif",
    ),
    "paid_today": (
        "Paid today · optional",
        "Payé aujourd’hui · facultatif",
    ),
    "package_help": (
        (
            "Creates a charge for this session package and an optional payment. Adds "
            "to purchased sessions. Scheduling lessons is a separate action."
        ),
        (
            "Crée une facture de frais pour ce forfait de séances et un paiement facu"
            "ltatif. Ajoute aux séances achetées. La programmation des cours est une "
            "action distincte."
        ),
    ),
    "days_remaining": (
        "Days remaining",
        "Jours restants",
    ),
    "pay_cash": (
        "Cash",
        "Espèces",
    ),
    "pay_card": (
        "Card / POS",
        "Carte / terminal",
    ),
    "pay_bank_transfer": (
        "Bank transfer",
        "Virement bancaire",
    ),
    "pay_cheque": (
        "Cheque",
        "Chèque",
    ),
    "pay_direct_debit": (
        "Direct debit",
        "Prélèvement",
    ),
    "pay_online": (
        "Online payment",
        "Paiement en ligne",
    ),
    "pay_other": (
        "Other",
        "Autre",
    ),
    "duration_minutes": (
        "Lesson duration · minutes",
        "Durée du cours · minutes",
    ),
    "lesson_fee": (
        "Fee per lesson",
        "Tarif par cours",
    ),
    "purchased_sessions": (
        "Purchased sessions",
        "Séances achetées",
    ),
    "terms_invalid": (
        "Check the lesson duration, fee and session count.",
        "Vérifiez la durée, le tarif et le nombre de séances.",
    ),
    "profile_terms": (
        "Lesson preferences",
        "Préférences des cours",
    ),
    "suggestions": (
        "Suggestions",
        "Suggestions",
    ),
    "missing_fee": (
        "Set a fee per lesson in the student profile.",
        "Définissez un tarif par cours dans le profil de l’élève.",
    ),
    "missing_teacher": (
        "Choose a regular teacher in the student profile.",
        "Choisissez un professeur habituel dans le profil de l’élève.",
    ),
    "backup_schedule": (
        "Automatic backup",
        "Sauvegarde automatique",
    ),
    "backup_every_0": (
        "Manual only",
        "Manuelle uniquement",
    ),
    "backup_every_1": (
        "Daily",
        "Tous les jours",
    ),
    "backup_every_7": (
        "Weekly",
        "Toutes les semaines",
    ),
    "backup_every_15": (
        "Every 15 days",
        "Tous les 15 jours",
    ),
    "backup_every_30": (
        "Monthly",
        "Tous les mois",
    ),
    "backup_schedule_help": (
        (
            "Backups run while the app is open and unlocked by the owner. A missed ba"
            "ckup runs on the next opening. Default destination: your private applica"
            "tion backup folder."
        ),
        (
            "Les sauvegardes s’effectuent lorsque l’application est ouverte et déverr"
            "ouillée par le propriétaire. Une sauvegarde manquée est effectuée à la p"
            "rochaine ouverture. Dossier par défaut : sauvegardes privées de l’applic"
            "ation."
        ),
    ),
    "backup_history": (
        "Backup history",
        "Historique des sauvegardes",
    ),
    "created": (
        "Created",
        "Création",
    ),
    "destination": (
        "Destination",
        "Destination",
    ),
    "factory_reset": (
        "Factory reset",
        "Réinitialisation",
    ),
    "reset_help": (
        (
            "Remove academy information, profiles, sessions, payments, settings and a"
            "ccounts. A verified safety backup is saved first. The software licence a"
            "nd trial expiry are preserved. Type RESET to confirm."
        ),
        (
            "Supprimer les informations de l’école, profils, cours, paiements, paramè"
            "tres et comptes. Une sauvegarde de sécurité vérifiée est créée avant. La"
            " licence et l’expiration de l’essai sont conservées. Saisissez RESET pou"
            "r confirmer."
        ),
    ),
    "reset_confirmation": (
        "Type RESET to confirm.",
        "Saisissez RESET pour confirmer.",
    ),
    "reset_done": (
        "Reset complete. Reopen the app for first-run setup. Safety backup:",
        (
            "Réinitialisation terminée. Rouvrez l’application pour la configuration i"
            "nitiale. Sauvegarde de sécurité :"
        ),
    ),
    "smart_import_help": (
        (
            "Excel (.xlsx), CSV, TSV, text tables or JSON. Match columns, review all "
            "rows, then import. Dates: YYYY-MM-DD or DD/MM/YYYY, Gregorian. Amounts a"
            "re positive payments in major currency units. Existing profiles are reus"
            "ed; conflicting data is not overwritten."
        ),
        (
            "Excel (.xlsx), CSV, TSV, tableaux texte ou JSON. Associez les colonnes, "
            "vérifiez les lignes puis importez. Dates grégoriennes : AAAA-MM-JJ ou JJ"
            "/MM/AAAA. Montants : paiements positifs en unités monétaires principales"
            ". Les profils existants sont réutilisés ; les données contradictoires ne"
            " sont pas écrasées."
        ),
    ),
    "column_mapping": (
        "Match columns",
        "Associer les colonnes",
    ),
    "ignore_column": (
        "Ignore",
        "Ignorer",
    ),
    "preview_import": (
        "Review import",
        "Vérifier l’import",
    ),
    "first_name": (
        "First name",
        "Prénom",
    ),
    "last_name": (
        "Last name",
        "Nom de famille",
    ),
    "import_date_invalid": (
        ("A payment needs a valid Gregorian date. Convert other calendar dates before importing."),
        (
            "Un paiement nécessite une date grégorienne valide. Convertissez les autr"
            "es calendriers avant l’import."
        ),
    ),
    "import_format": (
        (
            "Supported formats: XLSX, CSV, TSV, TXT tables and JSON arrays. Convert o"
            "ther formats first."
        ),
        (
            "Formats pris en charge : XLSX, CSV, TSV, tableaux TXT et listes JSON. Co"
            "nvertissez les autres formats avant."
        ),
    ),
    "import_formula": (
        (
            "The sheet contains formulas. Export values only to CSV or a new workbook"
            " before importing."
        ),
        (
            "La feuille contient des formules. Exportez uniquement les valeurs vers C"
            "SV ou un nouveau classeur avant l’import."
        ),
    ),
    "import_profile_conflict": (
        ("An existing profile has different data. Correct the file or ignore those columns."),
        (
            "Un profil existant contient des données différentes. Corrigez le fichier"
            " ou ignorez ces colonnes."
        ),
    ),
    "import_payment_duplicate": (
        (
            "A payment already has the same student, date, amount, method and referen"
            "ce. Remove the duplicate or add a distinct reference."
        ),
        (
            "Un paiement possède déjà les mêmes élève, date, montant, méthode et réfé"
            "rence. Supprimez le doublon ou ajoutez une référence distincte."
        ),
    ),
    "import_currency": (
        "Student lesson fees must use the academy currency.",
        "Les tarifs des cours doivent utiliser la devise de l’école.",
    ),
    "finance_exchange": (
        "Finance export · CSV + JSON",
        "Export financier · CSV + JSON",
    ),
    "finance_exchange_help": (
        (
            "Documented finance exchange for MoneyGuard integration: stable IDs, date"
            ", currency, integer amounts, payment method and references. Exact MoneyG"
            "uard compatibility requires its import schema."
        ),
        (
            "Échange financier documenté pour l’intégration MoneyGuard : identifiants"
            " stables, date, devise, montants entiers, méthode et références. La comp"
            "atibilité exacte avec MoneyGuard nécessite son schéma d’import."
        ),
    ),
    "bank_review": (
        "Check bank statement",
        "Vérifier un relevé bancaire",
    ),
    "bank_help": (
        (
            "Import incoming payments with Date, Amount, Currency and Reference. Matc"
            "hing is read-only: exact date, amount, currency and reference if present"
            ". Ambiguous matches require review. This does not certify a statement or"
            " include expenses."
        ),
        (
            "Importez les encaissements avec Date, Montant, Devise et Référence. Rapp"
            "rochement en lecture seule : date, montant, devise et référence si dispo"
            "nible. Les correspondances ambiguës nécessitent une vérification. Cela n"
            "e certifie pas le relevé et n’inclut pas les dépenses."
        ),
    ),
    "matched": (
        "Matched",
        "Rapproché",
    ),
    "unmatched": (
        "No matching payment",
        "Aucun paiement correspondant",
    ),
    "ambiguous": (
        "Ambiguous / repeated",
        "Ambigu / répété",
    ),
    "new": (
        "New profile",
        "Nouveau profil",
    ),
    "existing": (
        "Existing profile",
        "Profil existant",
    ),
    "missing_from_bank": (
        "Ledger payments absent from this file",
        "Paiements du journal absents de ce fichier",
    ),
}
