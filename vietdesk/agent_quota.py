"""Read documented quota fields and expose a small, read-only dashboard snapshot."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from queue import Empty, Queue
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time

from .settings import location


SOURCES = ("Claude Code", "Codex", "Antigravity")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _object(value):
    return value if isinstance(value, dict) else {}


def _number(value):
    if type(value) in (float, int) and math.isfinite(value):
        return value
    return None


def _reset(value):
    number = _number(value)
    if number is not None and 0 < number < 32_503_680_000:
        return int(number)
    if isinstance(value, str):
        with suppress(ValueError, OverflowError, OSError):
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo:
                return _reset(parsed.timestamp())
    return None


def _row(name, remaining, unit, resets):
    if _number(remaining) is None or remaining < 0 or (unit == "%" and remaining > 100):
        return None
    if not isinstance(name, str) or not re.fullmatch(r"[\w .+/()-]{1,80}", name):
        name = "Quota"
    return {"name": name, "remaining": round(remaining, 2), "unit": unit, "reset_at": _reset(resets)}


def claude_rows(payload):
    limits = _object(_object(payload).get("rate_limits"))
    rows = []
    for key, name in (("five_hour", "5 giờ"), ("seven_day", "7 ngày")):
        window = _object(limits.get(key))
        used = _number(window.get("used_percentage"))
        if used is not None and 0 <= used <= 100:
            rows.append(_row(name, 100 - used, "%", window.get("resets_at")))
    return rows


def codex_rows(payload):
    result = _object(payload)
    buckets = _object(result.get("rateLimitsByLimitId")) or {"codex": result.get("rateLimits")}
    rows = []
    for key, raw in list(buckets.items())[:12]:
        bucket = _object(raw)
        label = bucket.get("limitName") or key
        for kind in ("primary", "secondary"):
            window = _object(bucket.get(kind))
            used = _number(window.get("usedPercent"))
            mins = _number(window.get("windowDurationMins"))
            if used is not None and 0 <= used <= 100:
                name = f"{label} ({mins:g} phút)" if mins else str(label)
                rows.append(_row(name, 100 - used, "%", window.get("resetsAt")))
    return rows


def antigravity_rows(payload):
    buckets = _object(_object(payload).get("quota"))
    rows = []
    for key, raw in list(buckets.items())[:24]:
        bucket = _object(raw)
        if bucket.get("disabled") is True:
            continue
        fraction = _number(bucket.get("remaining_fraction"))
        quota = _number(bucket.get("remaining_amount"))
        row = _row(key, fraction * 100 if fraction is not None else quota,
                   "%" if fraction is not None else "", bucket.get("reset_time"))
        if row:
            rows.append(row)
    return rows


def _codex_program():
    executable = shutil.which("codex.exe") or shutil.which("codex")
    if executable and Path(executable).suffix.lower() not in (".cmd", ".bat"):
        return executable
    raise RuntimeError("Cần Codex CLI trên PATH.")


def read_codex():
    with subprocess.Popen([_codex_program(), "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, encoding="utf-8", errors="replace",
                          creationflags=NO_WINDOW) as process:
        replies = Queue()

        def read_replies():
            for line in process.stdout:
                with suppress(ValueError):
                    data = _object(json.loads(line))
                    if data.get("id") in (1, 2):
                        replies.put(data)
            replies.put({"error": True})

        def send(message):
            process.stdin.write(json.dumps(message) + "\n")
            process.stdin.flush()

        threading.Thread(target=read_replies, daemon=True).start()
        try:
            send({"id": 1, "method": "initialize", "params": {
                "clientInfo": {"name": "vietdesk", "title": "VietDesk", "version": "0.1.0"}}})
            if "error" in replies.get(timeout=8):
                raise RuntimeError("Codex App Server chưa sẵn sàng.")
            send({"method": "initialized"})
            send({"id": 2, "method": "account/rateLimits/read"})
            reply = replies.get(timeout=15)
            if "error" in reply:
                raise RuntimeError("Codex chưa trả quota.")
            return int(time.time()), codex_rows(reply.get("result"))
        except Empty:
            raise RuntimeError("Codex chưa trả quota.") from None
        finally:
            process.terminate()


def _statusline_path(source):
    name = "claude" if source == "Claude Code" else "antigravity"
    return location().parent / f"quota-{name}.json"


def read_statusline(source):
    with _statusline_path(source).open(encoding="utf-8") as saved:
        data = json.loads(saved.read(16384))
    return data["at"], data["rows"]


def publish_statusline(source, stdin):
    parser = claude_rows if source == "Claude Code" else antigravity_rows
    rows = parser(json.load(stdin))
    path = _statusline_path(source)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".vietdesk-", delete=False) as temp:
        scratch = Path(temp.name)
        json.dump({"at": int(time.time()), "rows": rows}, temp, ensure_ascii=False, allow_nan=False)
    try:
        scratch.replace(path)
    finally:
        scratch.unlink(missing_ok=True)


class AgentQuota:
    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="vietdesk-quota")
        self.lock = threading.Lock()
        self.enabled = set()
        self.pending = {}
        self.latest = {}
        self.due = {}
        self.closed = False

    def enable(self, source, enabled):
        with self.lock:
            if enabled:
                self.enabled.add(source)
                self.due[source] = 0
            else:
                self.enabled.discard(source)
                self.latest.pop(source, None)
                pending = self.pending.pop(source, None)
                if pending:
                    pending.cancel()

    def refresh(self):
        with self.lock:
            for source in self.enabled:
                self.due[source] = 0

    def snapshot(self):
        now = int(time.time())
        with self.lock:
            if self.closed:
                return []
            return [self._snapshot(source, now) for source in SOURCES if source in self.enabled]

    def _snapshot(self, source, now):
        pending = self.pending.get(source)
        if pending and pending.done():
            del self.pending[source]
            try:
                self.latest[source] = pending.result()
            except (OSError, RuntimeError, ValueError, KeyError, subprocess.SubprocessError):
                self.due[source] = now + (120 if source == "Codex" else 10)
        if source not in self.pending and now >= self.due.get(source, 0):
            self.due[source] = now + (120 if source == "Codex" else 5)
            if source == "Codex":
                self.pending[source] = self.pool.submit(read_codex)
            else:
                self.pending[source] = self.pool.submit(read_statusline, source)
        at, rows = self.latest.get(source, (0, []))
        stale = now - at > 300
        return {"source": source, "at": at, "stale": stale, "rows": rows}

    def close(self):
        with self.lock:
            self.closed = True
            self.enabled.clear()
            self.latest.clear()
            self.pool.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    source = {"claude": "Claude Code", "antigravity": "Antigravity"}.get(sys.argv[1] if len(sys.argv) == 2 else "")
    if not source:
        raise SystemExit("Dùng: python -m vietdesk.agent_quota claude|antigravity")
    try:
        publish_statusline(source, sys.stdin)
    except (OSError, ValueError):
        raise SystemExit("VietDesk chưa lưu được quota từ status line.") from None
