"""Release EN/FR catalog."""

MESSAGES = {
    "accounts": ("Access & accounts", "Accès et comptes"),
    "sign_in": ("Sign in", "Se connecter"),
    "sign_in_help": (
        "Welcome back. Your academy stays on this computer.",
        "Bon retour. Votre école reste sur cet ordinateur.",
    ),
    "create_owner": ("Create owner account", "Créer le compte propriétaire"),
    "create_owner_help": (
        "Choose a 4–8 digit PIN or a password of at least 10 characters. Save the recovery code.",
        "Protégez votre école avec un mot de passe d’au moins 10 caractères. Conservez "
        "le code de récupération.",
    ),
    "username": ("Username", "Identifiant"),
    "password": ("Password", "Mot de passe"),
    "confirm_password": ("Confirm password", "Confirmer le mot de passe"),
    "password_short": (
        "Choose 4–8 digits for a PIN, or 10–256 characters for a password.",
        "Choisissez un code de 4 à 8 chiffres, ou un mot de passe de 10 à 256 caractères.",
    ),
    "password_mismatch": ("The passwords do not match.", "Les mots de passe ne correspondent pas."),
    "account_invalid": (
        "Check the username and role; this name may already exist.",
        "Vérifiez l’identifiant et le rôle ; ce nom existe peut-être déjà.",
    ),
    "login_invalid": (
        "Check your username and password or recovery code.",
        "Vérifiez votre identifiant et votre mot de passe ou code de récupération.",
    ),
    "login_locked": (
        "Too many attempts. Wait one minute, then try again.",
        "Trop de tentatives. Attendez une minute puis réessayez.",
    ),
    "owner_required": (
        "Only the owner can change this.",
        "Seul le propriétaire peut modifier ceci.",
    ),
    "last_owner": (
        "Keep at least one active owner account.",
        "Conservez au moins un compte propriétaire actif.",
    ),
    "recovery_code": ("Owner recovery code", "Code de récupération du propriétaire"),
    "recovery_help": (
        "Save this code somewhere safe outside the app. It resets the owner password "
        "once. A new code replaces it after use.",
        "Conservez ce code en lieu sûr en dehors de l’application. Il réinitialise une "
        "fois le mot de passe du propriétaire. Un nouveau code le remplace après "
        "utilisation.",
    ),
    "copy_code": ("Copy code", "Copier le code"),
    "done": ("Done", "Terminé"),
    "recover_owner": ("Recover owner access", "Récupérer l’accès propriétaire"),
    "role": ("Role", "Rôle"),
    "role_owner": ("Owner", "Propriétaire"),
    "role_manager": ("Manager", "Gestionnaire"),
    "role_viewer": ("View only", "Lecture seule"),
    "accounts_help": (
        "Owner: identity, themes, accounts, licenses and restore. Manager: academy "
        "operations. View only: browse/export. Passwords protect app access; local "
        "files are not encrypted.",
        "Propriétaire : identité, thèmes, comptes, licences et restauration. "
        "Gestionnaire : opérations. Lecture seule : consultation/export. Les mots de "
        "passe protègent l’accès ; les fichiers locaux ne sont pas chiffrés.",
    ),
    "new_account": ("Add account", "Ajouter un compte"),
    "toggle_account": (
        "Enable / disable selected account",
        "Activer / désactiver le compte sélectionné",
    ),
    "reset_password": (
        "Reset selected account password",
        "Réinitialiser le mot de passe du compte",
    ),
    "read_only": (
        "This account or license allows viewing only. Ask the owner to enable changes.",
        "Ce compte ou cette licence permet uniquement la consultation. Demandez au "
        "propriétaire d’autoriser les modifications.",
    ),
    "lock_app": ("Lock workspace", "Verrouiller l’espace"),
    "already_open": (
        "This workspace is already open. Switch to its existing window.",
        "Cet espace est déjà ouvert. Revenez à sa fenêtre existante.",
    ),
    "trial": ("Trial", "Essai"),
    "license_required": (
        "Activate a license to save new changes. Your records and exports remain available.",
        "Activez une licence pour enregistrer des modifications. Vos données et exports "
        "restent accessibles.",
    ),
    "license_clock": (
        "Check the computer date. License time moved backwards or its local state is damaged.",
        "Vérifiez la date de l’ordinateur. La date de licence a reculé ou son état "
        "local est endommagé.",
    ),
    "trial_days": ("Trial days remaining", "Jours d’essai restants"),
    "gift_code": ("100% gift code", "Code cadeau 100%"),
    "gift_help": ("Enter your 3- or 6-month gift code", "Saisissez le code cadeau de 3 ou 6 mois"),
    "gift_request": ("Save free activation request", "Enregistrer la demande gratuite"),
    "gift_months": ("months", "mois"),
    "gift_invalid": (
        "This gift code or request is invalid.",
        "Ce code ou cette demande est invalide.",
    ),
    "gift_used": (
        "This code was already redeemed for another academy.",
        "Ce code a déjà été utilisé pour une autre école.",
    ),
    "gift_pending": (
        "Amount due: 0. Send this request to the publisher and import the signed license returned. "
        "The gift is activated after license verification; no card is required.",
        "Montant dû : 0. Envoyez la demande à l’éditeur, puis importez la licence signée reçue. "
        "Le cadeau est activé après vérification ; aucune carte n’est requise.",
    ),
    "welcome_back": ("Welcome back", "Bon retour"),
    "private_offline": ("PRIVATE & OFFLINE", "PRIVÉ & HORS LIGNE"),
    "entry_unlock_hint": (
        "Enter your private PIN or password to unlock your academy.",
        "Saisissez votre code ou mot de passe pour ouvrir votre école.",
    ),
    "entry_create_hint": (
        "Choose a short PIN for everyday entry. Keep your recovery code safe.",
        "Choisissez un code court pour vous connecter. Conservez le code de récupération.",
    ),
    "set_entry_pin": ("Your private entry", "Votre accès privé"),
    "entry_secret": ("PIN or password", "Code ou mot de passe"),
    "confirm_pin": ("Confirm your PIN or password", "Confirmez votre code ou mot de passe"),
    "pin_placeholder": (
        "4–8 digits, or a longer password",
        "4 à 8 chiffres, ou un mot de passe long",
    ),
    "entry_placeholder": ("Your PIN or existing password", "Votre code ou mot de passe actuel"),
    "unlock_academy": ("Unlock my academy", "Ouvrir mon école"),
    "switch_account": ("Switch account", "Changer de compte"),
    "your_name": ("Your name", "Votre nom"),
    "continue_workspace": ("I saved my code · Continue", "Code conservé · Continuer"),
    "entry_failed": (
        "Unable to open the workspace. Your saved records are safe. "
        "Try again or check the app log.",
        "Impossible d’ouvrir l’espace. Vos données sont conservées. "
        "Réessayez ou consultez le journal.",
    ),
    "entry_identity": ("Make it yours", "Un espace à votre image"),
    "entry_identity_hint": (
        "Your name, your academy, your email. Everything else comes next.",
        "Votre nom, votre école, votre e-mail. Le reste vient ensuite.",
    ),
    "entry_brand": ("Your academy, your style", "Votre école, votre style"),
    "entry_brand_hint": (
        "Choose a logo and a look. You can change everything later in Brand Studio.",
        "Choisissez un logo et un style. Tout reste modifiable dans le Studio de marque.",
    ),
    "entry_location": ("Where music happens", "Le lieu de votre musique"),
    "entry_location_hint": (
        "Choose your country. Currency and time zone are filled automatically.",
        "Choisissez le pays. La devise et le fuseau sont proposés automatiquement.",
    ),
    "entry_schedule": ("Your everyday rhythm", "Votre rythme quotidien"),
    "entry_schedule_hint": (
        "Keep the suggested hours, or adjust them. Extra details are optional.",
        "Gardez les horaires proposés ou adaptez-les. Les détails restent facultatifs.",
    ),
    "entry_more_optional": (
        "Add contact & backup details (optional)",
        "Coordonnées et sauvegarde (facultatif)",
    ),
    "entry_theme": ("Academy look", "Style de l’école"),
    "entry_step": ("Step", "Étape"),
    "open_workspace": ("Open my academy", "Ouvrir mon école"),
    "change_my_pin": ("Change my entry PIN", "Changer mon code d’accès"),
    "current_secret": ("Current PIN or password", "Code ou mot de passe actuel"),
    "choose_quick_pin": ("Make the next entry easier", "Simplifiez la prochaine connexion"),
    "quick_pin_hint": (
        "Choose a short numeric PIN to replace your current entry password. "
        "Your records and recovery code stay the same.",
        "Choisissez un code court pour remplacer votre mot de passe d’accès. "
        "Vos données et votre code de récupération restent identiques.",
    ),
    "quick_pin_digits": ("4–8 digits", "4 à 8 chiffres"),
    "quick_pin_invalid": ("Enter a PIN with 4–8 digits.", "Saisissez un code de 4 à 8 chiffres."),
    "save_quick_pin": ("Save my PIN & enter", "Enregistrer le code et entrer"),
    "keep_current_secret": ("Keep my current password", "Garder mon mot de passe actuel"),
}
