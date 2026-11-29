import re

from copy import deepcopy
from django.core.exceptions import ValidationError

from .settings_schema import SETTINGS_SCHEMA_VERSION


LOCALE_PATTERN = re.compile(
    r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})*$"
)


EXPECTED_SETTINGS_KEYS = {
    "schema_version",
    "regional_preferences",
    "application_preferences",
    "notification_preferences",
    "public_website_preferences",
}


SECTION_KEYS = {
    "regional_preferences": {
        "locale",
    },

    "application_preferences": {
        "applications_enabled",
    },

    "notification_preferences": {
        "email_enabled",
        "sms_enabled",
    },

    "public_website_preferences": {
        "show_contact_email",
        "show_contact_phone",
        "show_registered_address",
        "show_operational_address",
    },
}


def validate_organisation_settings(settings):
    """
    Validate the complete organisation settings configuration.

    Rules:
    - Settings must be a dictionary.
    - All required top-level sections must exist.
    - Unknown configuration keys are rejected.
    - Only supported schema versions are accepted.
    - Each section must be a dictionary.
    - Boolean settings must contain actual Boolean values.
    - Locale must follow the accepted language-tag format.

    Returns a validated copy of the settings.
    """

    if not isinstance(settings, dict):
        raise ValidationError({
            "settings": "Organisation settings must be a JSON object."
        })

    validated_settings = deepcopy(settings)

    # Validate top-level keys.
    supplied_keys = set(validated_settings.keys())

    missing_keys = EXPECTED_SETTINGS_KEYS - supplied_keys
    unknown_keys = supplied_keys - EXPECTED_SETTINGS_KEYS

    if missing_keys:
        raise ValidationError({
            "settings": (
                f"Missing required settings sections: "
                f"{', '.join(sorted(missing_keys))}."
            )
        })

    if unknown_keys:
        raise ValidationError({
            "settings": (
                f"Unsupported settings sections: "
                f"{', '.join(sorted(unknown_keys))}."
            )
        })

    # Validate schema version.
    schema_version = validated_settings["schema_version"]

    if type(schema_version) is not int:
        raise ValidationError({
            "settings.schema_version": "Schema version must be an integer."
        })

    if schema_version != SETTINGS_SCHEMA_VERSION:
        raise ValidationError({
            "settings.schema_version": (
                f"Unsupported schema version: {schema_version}."
            )
        })

    # Validate configuration sections.
    for section_name, expected_keys in SECTION_KEYS.items():

        section = validated_settings.get(section_name)

        if not isinstance(section, dict):
            raise ValidationError({
                f"settings.{section_name}": (
                    "This configuration section must be a JSON object."
                )
            })

        supplied_section_keys = set(section.keys())

        missing_section_keys = expected_keys - supplied_section_keys
        unknown_section_keys = supplied_section_keys - expected_keys

        if missing_section_keys:
            raise ValidationError({
                f"settings.{section_name}": (
                    f"Missing required settings: "
                    f"{', '.join(sorted(missing_section_keys))}."
                )
            })

        if unknown_section_keys:
            raise ValidationError({
                f"settings.{section_name}": (
                    f"Unsupported settings: "
                    f"{', '.join(sorted(unknown_section_keys))}."
                )
            })

    # Validate locale.
    locale = validated_settings["regional_preferences"]["locale"]

    if not isinstance(locale, str) or not LOCALE_PATTERN.fullmatch(locale):
        raise ValidationError({
            "settings.regional_preferences.locale": (
                "Enter a valid locale tag, such as en, en-GB or ha-NG."
            )
        })

    # Validate Boolean fields.
    boolean_fields = {
        "application_preferences": [
            "applications_enabled",
        ],

        "notification_preferences": [
            "email_enabled",
            "sms_enabled",
        ],

        "public_website_preferences": [
            "show_contact_email",
            "show_contact_phone",
            "show_registered_address",
            "show_operational_address",
        ],
    }

    for section_name, field_names in boolean_fields.items():

        section = validated_settings[section_name]

        for field_name in field_names:

            value = section[field_name]

            if type(value) is not bool:
                raise ValidationError({
                    f"settings.{section_name}.{field_name}": (
                        "This setting must be either true or false."
                    )
                })

    return validated_settings