"""Remember per-device layout and shared clipboard preferences without pairing secrets."""

import json
import os
from pathlib import Path
import re
import sys
import tempfile


DEFAULT_PROFILE = {
    "model": "Android",
    "monitor": "",
    "side": "right",
    "portal_top": 30,
    "portal_delay": 160,
    "shared_clipboard": True,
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
        portal_top = max(10, min(40, int(round(float(raw.get("portal_top", DEFAULT_PROFILE["portal_top"]))))))
    except (TypeError, ValueError):
        portal_top = DEFAULT_PROFILE["portal_top"]
    try:
        portal_delay = max(80, min(300, int(round(float(raw.get("portal_delay", DEFAULT_PROFILE["portal_delay"]))))))
    except (TypeError, ValueError):
        portal_delay = DEFAULT_PROFILE["portal_delay"]
    monitor = raw.get("monitor") if isinstance(raw.get("monitor"), str) else ""
    model = str(raw.get("model") or DEFAULT_PROFILE["model"])[:100]
    shared_clipboard = bool(raw.get("shared_clipboard", DEFAULT_PROFILE["shared_clipboard"]))
    return {
        "model": model,
        "monitor": monitor[:128],
        "side": side,
        "portal_top": portal_top,
        "portal_delay": portal_delay,
        "shared_clipboard": shared_clipboard,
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
    return {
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
