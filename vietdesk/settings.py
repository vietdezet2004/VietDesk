"""Remember per-device layout and shared clipboard preferences without pairing secrets."""

import json
import os
from pathlib import Path
import re
import sys
import tempfile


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
    except (TypeError, ValueError):
        portal_top = DEFAULT_PROFILE["portal_top"]
    if int(raw.get("layout_version", 1) or 1) < LAYOUT_VERSION:
        # Older profiles used a long 55% portal in the middle; move to the short bottom portal.
        portal_top = DEFAULT_PROFILE["portal_top"]
    try:
        portal_delay = max(80, min(300, int(round(float(raw.get("portal_delay", DEFAULT_PROFILE["portal_delay"]))))))
    except (TypeError, ValueError):
        portal_delay = DEFAULT_PROFILE["portal_delay"]
    monitor = raw.get("monitor") if isinstance(raw.get("monitor"), str) else ""
    model = str(raw.get("model") or DEFAULT_PROFILE["model"])[:100]
    # Preserve the earlier default for profiles saved before this field existed.
    shared_clipboard = bool(raw.get("shared_clipboard", True))
    last_endpoint = str(raw.get("last_endpoint") or "").strip()[:64]
    return {
        "model": model,
        "monitor": monitor[:128],
        "side": side,
        "portal_top": portal_top,
        "layout_version": LAYOUT_VERSION,
        "portal_delay": portal_delay,
        "shared_clipboard": shared_clipboard,
        "preview_audio": bool(raw.get("preview_audio", False)),
        "auto_dnd": bool(raw.get("auto_dnd", False)),
        "notif_sync": bool(raw.get("notif_sync", False)),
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


def read():
    try:
        saved = json.loads(location().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return saved if isinstance(saved, dict) else {}


def write(settings):
    path = location()
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=".vietdesk-", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(settings, file, ensure_ascii=False, indent=2)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
