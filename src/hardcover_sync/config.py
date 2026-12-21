import json
import os

from calibre.utils.config import JSONConfig
from calibre_plugins.hardcover_sync.hcl_graphql.client import (
    DEFAULT_REQUESTS_PER_MINUTE,
    get_configured_requests_per_minute,
)

# Hardcover privacy_setting_id values.
PRIVACY_PUBLIC = 1
PRIVACY_FOLLOWERS = 2
PRIVACY_PRIVATE = 3
PRIVACY_IDS = (PRIVACY_PUBLIC, PRIVACY_FOLLOWERS, PRIVACY_PRIVATE)

PLUGIN_PREFS = JSONConfig("plugins/Hardcover Sync.json")
METADATA_PREFS = JSONConfig("metadata_sources/Hardcover.json")

PLUGIN_PREFS.defaults["api_key"] = ""
PLUGIN_PREFS.defaults["requests_per_minute"] = DEFAULT_REQUESTS_PER_MINUTE
PLUGIN_PREFS.defaults["auto_push"] = False
PLUGIN_PREFS.defaults["auto_push_prompted"] = False
PLUGIN_PREFS.defaults["journal_privacy_id"] = PRIVACY_PUBLIC


def get_auto_push() -> bool:
    """Whether edits to synced columns should push to Hardcover automatically."""
    return bool(PLUGIN_PREFS.get("auto_push", False))


def set_auto_push(value: bool) -> None:
    PLUGIN_PREFS["auto_push"] = bool(value)


def auto_push_prompted() -> bool:
    """Whether the user has already been asked about auto-push behaviour."""
    return bool(PLUGIN_PREFS.get("auto_push_prompted", False))


def set_auto_push_prompted(value: bool) -> None:
    PLUGIN_PREFS["auto_push_prompted"] = bool(value)


def get_journal_privacy_id() -> int:
    """Who can see the notes and quotes that a push adds to Hardcover."""
    value = PLUGIN_PREFS.get("journal_privacy_id", PRIVACY_PUBLIC)
    return value if value in PRIVACY_IDS else PRIVACY_PUBLIC


def set_journal_privacy_id(value: int) -> None:
    PLUGIN_PREFS["journal_privacy_id"] = int(value)


def get_api_key() -> str:
    key = str(PLUGIN_PREFS.get("api_key", "") or "").strip()
    if key:
        return key
    return str(METADATA_PREFS.get("api_key", "") or "").strip()


def get_requests_per_minute() -> int:
    value = PLUGIN_PREFS.get("requests_per_minute", DEFAULT_REQUESTS_PER_MINUTE)
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return DEFAULT_REQUESTS_PER_MINUTE


def _rate_config_path() -> str:
    base = os.environ.get("CALIBRE_CONFIG_DIRECTORY")
    if not base:
        for candidate in (
            os.path.join(os.path.expanduser("~"), "Library", "Preferences", "calibre"),
            os.path.join(os.path.expanduser("~"), ".config", "calibre"),
        ):
            if os.path.isdir(candidate):
                base = candidate
                break
        else:
            base = os.path.join(
                os.path.expanduser("~"), "Library", "Preferences", "calibre"
            )
    return os.path.join(base, "hardcover_api.json")


def sync_rate_limit_config() -> None:
    """Publish the Lists plugin rate limit for all Hardcover API clients."""
    rpm = get_requests_per_minute()
    path = _rate_config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump({"requests_per_minute": rpm}, handle)


def ensure_plugin_prefs() -> None:
    """Ensure Lists prefs exist, reusing the metadata plugin API key when unset."""
    api_key = str(PLUGIN_PREFS.get("api_key", "") or "").strip()
    if not api_key:
        metadata_key = str(METADATA_PREFS.get("api_key", "") or "").strip()
        if metadata_key:
            PLUGIN_PREFS["api_key"] = metadata_key

    if get_configured_requests_per_minute() != get_requests_per_minute():
        sync_rate_limit_config()
