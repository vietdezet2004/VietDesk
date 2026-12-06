"""Lightweight battery and storage telemetry over a single ADB shell probe."""

from dataclasses import dataclass

SPLIT_MARKER = "---VIETDESK-DF---"


@dataclass(frozen=True)
class DeviceTelemetry:
    battery_percent: int | None = None
    charging: bool = False
    free_gb: float | None = None

    def badge_text(self):
        parts = []
        if self.battery_percent is not None:
            icon = "⚡" if self.charging else "🔋"
            parts.append(f"{icon} {self.battery_percent}%")
        if self.free_gb is not None:
            parts.append(f"Trống {self.free_gb:.1f} GB")
        return " · ".join(parts)


def parse_battery(text):
    values = {}
    for raw_line in (text or "").splitlines():
        if ":" not in raw_line:
            continue
        key, _, val = raw_line.partition(":")
        values[key.strip().lower()] = val.strip().lower()
    try:
        level = int(values["level"])
        scale = int(values.get("scale", "100"))
        if scale <= 0:
            return None, False
        percent = max(0, min(100, round(level * 100 / scale)))
    except (KeyError, ValueError):
        return None, False
    charging = any(
        values.get(source) == "true"
        for source in ("ac powered", "usb powered", "wireless powered", "dock powered")
    ) or values.get("status") in ("2", "5")
    return percent, charging


def parse_storage_free_gb(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    if len(lines) < 2:
        return None
    for line in reversed(lines[1:]):
        cols = line.split()
        if len(cols) < 4:
            continue
        # Standard toybox `df -k /data`: Filesystem 1K-blocks Used Available Use% Mounted_on
        for candidate in (cols[-3], cols[3] if len(cols) > 3 else ""):
            if candidate.isdigit():
                kib = int(candidate)
                if kib >= 0:
                    return round(kib / (1024 * 1024), 1)
    return None


def fetch_telemetry(adb, serial):
    script = f"dumpsys battery 2>/dev/null; echo {SPLIT_MARKER}; df -k /data 2>/dev/null"
    output = adb.run("shell", script, serial=serial, timeout=6)
    batt_part, _, df_part = output.partition(SPLIT_MARKER)
    percent, charging = parse_battery(batt_part)
    free_gb = parse_storage_free_gb(df_part)
    return DeviceTelemetry(percent, charging, free_gb)


class LowBatteryTracker:
    """Trigger at most one low-battery alert per discharge cycle."""

    def __init__(self, low_threshold=15, reset_threshold=20):
        self.low_threshold = low_threshold
        self.reset_threshold = reset_threshold
        self.warned = False

    def reset(self):
        self.warned = False

    def should_warn(self, telemetry):
        if telemetry is None or telemetry.battery_percent is None:
            return False
        if telemetry.charging or telemetry.battery_percent >= self.reset_threshold:
            self.warned = False
            return False
        if telemetry.battery_percent <= self.low_threshold and not self.warned:
            self.warned = True
            return True
        return False
