"""Opt-in Do Not Disturb guard that preserves pre-existing user DND settings."""

from contextlib import suppress


class DndGuard:
    """Enable Android priority DND during presentations only when DND was previously off."""

    def __init__(self):
        self._changed_by_us = False
        self._adb = None
        self._serial = None

    @property
    def active(self):
        return self._changed_by_us

    def enter(self, adb, serial):
        if not adb or not serial:
            return False
        if self._changed_by_us and self._serial == serial:
            return True
        raw = adb.run("shell", "settings get global zen_mode", serial=serial, timeout=4).strip()
        mode = raw.splitlines()[0].strip() if raw else ""
        if mode != "0":
            # User already has DND enabled (1/2/3) or setting is unreadable: do not override.
            self._changed_by_us = False
            self._adb = None
            self._serial = None
            return False
        adb.run("shell", "cmd notification set_dnd priority", serial=serial, timeout=4)
        self._changed_by_us = True
        self._adb = adb
        self._serial = serial
        return True

    def exit(self, adb=None, serial=None):
        if not self._changed_by_us:
            return False
        target_adb = adb or self._adb
        target_serial = serial or self._serial
        self._changed_by_us = False
        self._adb = None
        self._serial = None
        if target_adb and target_serial:
            with suppress(OSError, RuntimeError, Exception):
                target_adb.run("shell", "cmd notification set_dnd off", serial=target_serial, timeout=4)
            return True
        return False
