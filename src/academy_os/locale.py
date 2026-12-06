"""EN/FR message catalog and country metadata, without network services."""

import gettext

import pycountry
from babel import Locale
from babel.core import get_global

from academy_os.agenda_locale import MESSAGES as AGENDA
from academy_os.experience_locale import MESSAGES as EXPERIENCE
from academy_os.workflow_locale import MESSAGES as WORKFLOW

MESSAGES = {
    "theme_name": ("Theme name", "Nom du thème"),
    "asset_invalid": (
        "The selected image is unavailable. Choose it again.",
        "L’image sélectionnée est indisponible. Sélectionnez-la à nouveau.",
    ),
    "unsaved": (
        "You have unsaved changes. Discard them?",
        "Des modifications ne sont pas enregistrées. Les abandonner ?",
    ),
    "discard": ("Discard", "Abandonner"),
    "dashboard": ("Overview", "Vue d’ensemble"),
    "students": ("Students", "Élèves"),
    "teachers": ("Teachers", "Professeurs"),
    "schedule": ("Schedule", "Planning"),
    "finance": ("Finance", "Finances"),
    "brand": ("Brand Studio", "Studio de marque"),
    "settings": ("Academy settings", "Paramètres"),
    "search": ("Search your workspace…  Ctrl+K", "Rechercher…  Ctrl+K"),
    "welcome": ("A beautiful space for your academy.", "Un bel espace pour votre école."),
    "subtitle": (
        "Your music. Your identity. One workspace.",
        "Votre musique. Votre identité. Un espace.",
    ),
    "sample": ("DESIGN PREVIEW · SAMPLE DATA", "APERÇU DU DESIGN · DONNÉES FICTIVES"),
    "active": ("Active students", "Élèves actifs"),
    "lessons": ("Lessons this week", "Cours cette semaine"),
    "revenue": ("Monthly revenue", "Revenus du mois"),
    "attendance": ("Attendance", "Présence"),
    "later": (
        "This module arrives in a later phase.",
        "Ce module arrivera dans une phase ultérieure.",
    ),
    "offline": ("Local workspace • Offline ready", "Espace local • Disponible hors ligne"),
    "setup": ("Create your academy", "Créer votre école"),
    "identity": ("01 / Academy identity", "01 / Identité de l’école"),
    "operations": ("02 / Working preferences", "02 / Préférences de travail"),
    "branding": ("03 / Make it yours", "03 / À votre image"),
    "optional": (
        "Only the academy name is required. Everything is editable later.",
        "Seul le nom est obligatoire. Tout reste modifiable.",
    ),
    "name": ("Academy name", "Nom de l’école"),
    "country": ("Country / territory", "Pays / territoire"),
    "address": ("Address", "Adresse"),
    "phone": ("Phone", "Téléphone"),
    "email": ("Email", "E-mail"),
    "website": ("Website (https://…)", "Site web (https://…)"),
    "manager": ("Manager", "Responsable"),
    "currency": ("Currency", "Devise"),
    "timezone": ("Time zone", "Fuseau horaire"),
    "days": ("Working days", "Jours d’ouverture"),
    "opens": ("Opens", "Ouverture"),
    "closes": ("Closes", "Fermeture"),
    "backup_folder": (
        "Backup folder (reserved for later backup service)",
        "Dossier de sauvegarde (service à venir)",
    ),
    "save": ("Save changes", "Enregistrer"),
    "cancel": ("Cancel", "Annuler"),
    "next": ("Continue", "Continuer"),
    "back": ("Back", "Retour"),
    "finish": ("Open my workspace", "Ouvrir mon espace"),
    "choose": ("Choose…", "Choisir…"),
    "clear": ("Clear", "Effacer"),
    "primary": ("Primary color", "Couleur principale"),
    "secondary": ("Secondary color", "Couleur secondaire"),
    "accent": ("Accent color", "Couleur d’accent"),
    "font_color": ("Text color", "Couleur du texte"),
    "mode": ("Appearance", "Apparence"),
    "background": ("Background", "Arrière-plan"),
    "background_image": ("Custom background", "Arrière-plan personnalisé"),
    "glass": ("Glass intensity", "Intensité du verre"),
    "transparency": ("Card transparency", "Transparence des cartes"),
    "radius": ("Corner radius", "Arrondi des coins"),
    "density": ("Density", "Densité"),
    "font": ("Font", "Police"),
    "logo": ("Academy logo", "Logo de l’école"),
    "banner": ("Academy banner", "Bannière de l’école"),
    "preset": ("Theme preset", "Thème prédéfini"),
    "live": ("LIVE PREVIEW", "APERÇU EN DIRECT"),
    "saved": ("Changes saved locally.", "Modifications enregistrées localement."),
    "error": ("Unable to save", "Enregistrement impossible"),
    "name_required": ("Enter an academy name.", "Saisissez le nom de l’école."),
    "country_invalid": ("Select a valid country.", "Sélectionnez un pays valide."),
    "currency_invalid": ("Select a valid currency.", "Sélectionnez une devise valide."),
    "timezone_invalid": ("Select a valid time zone.", "Sélectionnez un fuseau horaire valide."),
    "email_invalid": ("Check the email address.", "Vérifiez l’adresse e-mail."),
    "website_invalid": (
        "Use an http:// or https:// website address.",
        "Utilisez une adresse http:// ou https://.",
    ),
    "hours_invalid": (
        "Closing time must follow opening time.",
        "La fermeture doit suivre l’ouverture.",
    ),
    "color_invalid": ("Choose valid colors.", "Choisissez des couleurs valides."),
    "theme_invalid": ("Check theme settings.", "Vérifiez les paramètres du thème."),
    "language_invalid": ("Choose English or French.", "Choisissez l’anglais ou le français."),
    "no_results": ("No matching pages", "Aucune page correspondante"),
    "ready": ("Your next chapter starts here", "Votre prochain chapitre commence ici"),
    "empty": (
        "Personalize your academy and prepare your workspace. "
        "Business modules will connect here in future phases.",
        "Personnalisez votre école et préparez votre espace. "
        "Les modules métier seront connectés ici lors des prochaines phases.",
    ),
}


class Translator:
    def __init__(self, language="en"):
        if language not in ("en", "fr"):
            raise ValueError("language_invalid")
        self.language = language

    def __call__(self, key):
        from academy_os.business_locale import MESSAGES as BUSINESS
        from academy_os.class_locale import MESSAGES as CLASSES
        from academy_os.completion_locale import MESSAGES as COMPLETION
        from academy_os.conductor_locale import MESSAGES as CONDUCTOR
        from academy_os.copilot_locale import MESSAGES as COPILOT
        from academy_os.future_locale import MESSAGES as FUTURE
        from academy_os.manager_locale import MESSAGES as MANAGER
        from academy_os.phase4_locale import MESSAGES as PHASE4
        from academy_os.phase7_locale import MESSAGES as PHASE7
        from academy_os.phase56_locale import MESSAGES as PHASE56
        from academy_os.release_locale import MESSAGES as RELEASE

        catalog = next(
            (
                c
                for c in (
                    COPILOT,
                    CONDUCTOR,
                    MANAGER,
                    CLASSES,
                    WORKFLOW,
                    AGENDA,
                    EXPERIENCE,
                    FUTURE,
                    COMPLETION,
                    MESSAGES,
                    BUSINESS,
                    PHASE4,
                    PHASE56,
                    PHASE7,
                    RELEASE,
                )
                if key in c
            ),
            None,
        )
        if catalog is None:
            raise KeyError(key)
        return catalog[key][self.language == "fr"]


def countries(language):
    catalog = gettext.translation(
        "iso3166-1", pycountry.LOCALES_DIR, languages=[language], fallback=True
    )
    return sorted((catalog.gettext(c.name), c.alpha_2) for c in pycountry.countries)


def country_defaults(code):
    currencies = get_global("territory_currencies").get(code, [])
    current = [item[0] for item in currencies if item[2] is None and item[3]]
    zones = get_global("territory_zones").get(code, [])
    return (current[0] if current else "USD", zones[0] if zones else "UTC")


def weekdays(language):
    return [Locale.parse(language).days["format"]["wide"][i] for i in range(7)]
