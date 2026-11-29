from copy import deepcopy


SETTINGS_SCHEMA_VERSION = 1


DEFAULT_ORGANISATION_SETTINGS = {
    "schema_version": SETTINGS_SCHEMA_VERSION,

    "regional_preferences": {
        "locale": "en",
    },

    "application_preferences": {
        "applications_enabled": True,
    },

    "notification_preferences": {
        "email_enabled": True,
        "sms_enabled": False,
    },

    "public_website_preferences": {
        "show_contact_email": True,
        "show_contact_phone": True,
        "show_registered_address": False,
        "show_operational_address": False,
    },
}


def get_default_organisation_settings():
    """
    Return a fresh copy of the default organisation settings.

    deepcopy prevents one organisation's configuration changes
    from modifying the shared default configuration.
    """
    return deepcopy(DEFAULT_ORGANISATION_SETTINGS)