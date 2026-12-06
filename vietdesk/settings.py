"""Remember a confirmed device fingerprint without keeping any pairing secrets."""

import json
import os
from pathlib import Path
import re
import sys
import tempfile


def location():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", Path.home())) / "VietDesk" / "settings.json"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "vietdesk" / "settings.json"


def valid_guid(value):
    return isinstance(value, str) and bool(re.fullmatch(r"adb-[A-Za-z0-9_-]{1,100}", value))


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
            json.dump(settings, file, ensure_ascii=False)
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)
