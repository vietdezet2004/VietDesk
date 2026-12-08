"""Remember per-device layout and shared clipboard preferences without pairing secrets."""

import json
import os
from pathlib import Path
import re
import sys
import tempfile

from .adb import endpoint
from .actions import PACKAGE_NAME


LAYOUT_VERSION = 2

DEFAULT_PROFILE = {
    "model": "Android",
    "monitor": "",
    "side": "right",
    "portal_top": 70,
    "layout_version": LAYOUT_VERSION,
    "portal_delay": 160,
    "shared_clipboard": False,
    "preview_audio": False,
    "auto_dnd": False,
    "notif_sync": False,
    "auto_reconnect": False,
    "prefer_usb": False,
    "pinned_apps": (),
    "last_endpoint": "",
}


def location():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "VietDesk" / "settings.json"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "vietdesk" / "settings.json"


def valid_guid(value):
    return isinstance(value, str) and bool(re.fullmatch(r"adb-[A-Za-z0-9_-]{1,100}", value))


def sanitize_profile(raw):
    if not isinstance(raw, dict):
        raw = {}
    side = raw.get("side") if raw.get("side") in ("left", "right") else DEFAULT_PROFILE["side"]
    try:
        portal_top = max(5, min(70, int(round(float(raw.get("portal_top", DEFAULT_PROFILE["portal_top"]))))))
    except (TypeError, ValueError, OverflowError):
        portal_top = DEFAULT_PROFILE["portal_top"]
    try:
        layout_version = int(raw.get("layout_version", 1))
    except (TypeError, ValueError, OverflowError):
        layout_version = 1
    if layout_version < LAYOUT_VERSION:
        # Older profiles used a long 55% portal in the middle; move to the short bottom portal.
        portal_top = DEFAULT_PROFILE["portal_top"]
    try:
        portal_delay = max(80, min(300, int(round(float(raw.get("portal_delay", DEFAULT_PROFILE["portal_delay"]))))))
    except (TypeError, ValueError, OverflowError):
        portal_delay = DEFAULT_PROFILE["portal_delay"]
    monitor = raw.get("monitor") if isinstance(raw.get("monitor"), str) else ""
    model = str(raw.get("model") or DEFAULT_PROFILE["model"])[:100]
    try:
        last_endpoint = endpoint(str(raw.get("last_endpoint") or ""))
    except ValueError:
        last_endpoint = ""
    pins = raw.get("pinned_apps")
    pinned_apps = tuple(dict.fromkeys(package for package in pins if isinstance(package, str)
                                     and len(package) <= 250 and PACKAGE_NAME.fullmatch(package)))[:8] \
        if isinstance(pins, (tuple, list)) else ()
    return {
        "model": model,
        "monitor": monitor[:128],
        "side": side,
        "portal_top": portal_top,
        "layout_version": LAYOUT_VERSION,
        "portal_delay": portal_delay,
        "shared_clipboard": raw.get("shared_clipboard") is True,
        "preview_audio": raw.get("preview_audio") is True,
        "auto_dnd": raw.get("auto_dnd") is True,
        "notif_sync": raw.get("notif_sync") is True,
        "auto_reconnect": raw.get("auto_reconnect") is True,
        "prefer_usb": raw.get("prefer_usb") is True,
        "pinned_apps": pinned_apps,
        "last_endpoint": last_endpoint,
    }


def active_guid(saved):
    if not isinstance(saved, dict):
        return ""
    for key in ("last_guid", "guid"):
        candidate = saved.get(key)
        if valid_guid(candidate):
            return candidate
    return ""


def get_profile(saved, guid=""):
    if not isinstance(saved, dict):
        return dict(DEFAULT_PROFILE)
    target = guid if valid_guid(guid) else active_guid(saved)
    devices = saved.get("devices")
    if target and isinstance(devices, dict) and isinstance(devices.get(target), dict):
        return sanitize_profile(devices[target])
    if target and saved.get("guid") == target:
        return sanitize_profile(saved)
    return dict(DEFAULT_PROFILE)


def update_profile(saved, guid, **updates):
    state = dict(saved) if isinstance(saved, dict) else {}
    if not valid_guid(guid):
        return state
    devices = dict(state.get("devices")) if isinstance(state.get("devices"), dict) else {}
    current = get_profile(state, guid)
    current.update({k: v for k, v in updates.items() if v is not None})
    clean = sanitize_profile(current)
    devices[guid] = clean
    return state | {
        "guid": guid,
        "model": clean["model"],
        "last_guid": guid,
        "devices": devices,
    }


def _sanitize_state(saved):
    if not isinstance(saved, dict):
        return {}
    raw_devices = saved.get("devices")
    devices = {
        guid: sanitize_profile(profile)
        for guid, profile in raw_devices.items()
        if valid_guid(guid) and isinstance(profile, dict)
    } if isinstance(raw_devices, dict) else {}
    legacy = saved.get("guid")
    if valid_guid(legacy) and legacy not in devices:
        devices[legacy] = sanitize_profile(saved)
    guid = active_guid(saved)
    if guid:
        return {"last_guid": guid, "devices": devices}
    return {"devices": devices} if devices else {}


def read():
    try:
        saved = json.loads(location().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return _sanitize_state(saved)


def saved_profiles(saved):
    return _sanitize_state(saved).get("devices", {})


def write(settings):
    path = location()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".vietdesk-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(_sanitize_state(settings), file, ensure_ascii=False, indent=2)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
