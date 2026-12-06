"""RAM-only Android notification parser and context-aware Smart OTP extractor."""

from dataclasses import dataclass
import re


IGNORED_PACKAGES = {
    "android",
    "com.android.systemui",
    "com.android.providers.downloads",
    "com.miui.securitycenter",
    "com.miui.guardprovider",
}
RECORD_SPLIT_RE = re.compile(r"NotificationRecord\(")
PKG_RE = re.compile(r"\bpkg=([A-Za-z0-9_.]+)")
KEY_RE = re.compile(r"\bkey=([^\s\)]+)")
POST_TIME_RE = re.compile(r"\b(?:postTime|when)=(\d+)")
FLAGS_RE = re.compile(r"\bflags=0x([0-9a-fA-F]+)")
TYPED_TITLE_RE = re.compile(r"android\.title=(?:String|SpannableString)\s*\(([^\n\)]*)\)")
TYPED_TEXT_RE = re.compile(r"android\.text=(?:String|SpannableString)\s*\(([^\n\)]*)\)")
PLAIN_TITLE_RE = re.compile(r"^\s*android\.title=(.+)$", re.MULTILINE)
PLAIN_TEXT_RE = re.compile(r"^\s*android\.text=(.+)$", re.MULTILINE)

OTP_CONTEXT_RE = re.compile(
    r"\b("
    r"otp|passcode|verification|verify|auth\s*code|security\s*code|login\s*code|"
    r"mã\s*xác\s*thực|ma\s*xac\s*thuc|mã\s*xác\s*nhận|ma\s*xac\s*nhan|"
    r"mã\s*bảo\s*mật|ma\s*bao\s*mat|mã\s*đăng\s*nhập|ma\s*dang\s*nhap"
    r")\b",
    re.IGNORECASE,
)
OTP_CANDIDATE_RE = re.compile(r"(?<!\d)(?<!\d[/.-])(\d{4,8})(?![/.-]\d)(?!\d)")
UNIT_SUFFIX_RE = re.compile(r"^\s*(vnd|đ|đồng|dong|usd|s\b|giây|giay|phút|phut|gb|mb|%)", re.IGNORECASE)
DATE_PREFIX_RE = re.compile(r"(năm|nam|year)\s*$", re.IGNORECASE)


@dataclass(frozen=True)
class PhoneNotification:
    key: str
    package: str
    post_time: int
    title: str
    text: str
    redacted: bool = False


def _extract_field(block, typed_re, plain_re):
    match = typed_re.search(block)
    if match:
        return match.group(1).strip()
    match = plain_re.search(block)
    if match:
        val = match.group(1).strip()
        return "" if val == "null" else val
    return ""


def parse_notifications(dumpsys_text):
    """Parse active NotificationRecord entries from `dumpsys notification --noredact`."""
    if not dumpsys_text:
        return []
    parts = RECORD_SPLIT_RE.split(dumpsys_text)
    results = {}
    for block in parts[1:]:
        if "vietdesk-find" in block:
            continue
        pkg_match = PKG_RE.search(block)
        if not pkg_match:
            continue
        package = pkg_match.group(1)
        if package in IGNORED_PACKAGES:
            continue
        flags_match = FLAGS_RE.search(block)
        if flags_match:
            flags = int(flags_match.group(1), 16)
            # Skip ongoing events (0x2) and foreground services (0x40)
            if flags & 0x42:
                continue
        key_match = KEY_RE.search(block)
        post_match = POST_TIME_RE.search(block)
        post_time = int(post_match.group(1)) if post_match else 0
        key = key_match.group(1) if key_match else f"{package}:{post_time}"
        title = _extract_field(block, TYPED_TITLE_RE, PLAIN_TITLE_RE)
        text = _extract_field(block, TYPED_TEXT_RE, PLAIN_TEXT_RE)
        redacted = (
            title == "REDACTED"
            or text == "REDACTED"
            or "Sensitive notification content hidden" in text
            or "Nội dung nhạy cảm đã ẩn" in text
        )
        if not title and not text and not redacted:
            continue
        prev = results.get(key)
        if prev is None or post_time >= prev.post_time:
            results[key] = PhoneNotification(key, package, post_time, title[:120], text[:240], redacted)
    return sorted(results.values(), key=lambda item: item.post_time)


def extract_otp(title, text):
    """Extract a 4-8 digit OTP only when authentication keywords are present."""
    combined = f"{title or ''} {text or ''}".strip()
    if not combined or not OTP_CONTEXT_RE.search(combined):
        return None
    for match in OTP_CANDIDATE_RE.finditer(combined):
        code = match.group(1)
        before = combined[max(0, match.start() - 12):match.start()]
        after = combined[match.end():match.end() + 12]
        if UNIT_SUFFIX_RE.search(after) or DATE_PREFIX_RE.search(before):
            continue
        return code
    return None


def mask_otp(code):
    if not code or len(code) < 4:
        return "••••"
    if len(code) <= 5:
        return code[:2] + "•" * (len(code) - 2)
    return code[:2] + "•" * (len(code) - 4) + code[-2:]


class NotificationPoller:
    """Stateful diff tracker so only newly arrived notifications fire toasts."""

    def __init__(self, max_seen=200):
        self.max_seen = max_seen
        self.primed = False
        self.seen = {}
        self.redacted_warned = False

    def reset(self):
        self.primed = False
        self.seen.clear()
        self.redacted_warned = False

    def process_dump(self, dumpsys_text):
        parsed = parse_notifications(dumpsys_text)
        has_redacted = any(item.redacted for item in parsed)
        if not self.primed:
            for item in parsed:
                self.seen[item.key] = item.post_time
            self.primed = True
            warn_redacted = has_redacted and not self.redacted_warned
            if warn_redacted:
                self.redacted_warned = True
            return [], None, warn_redacted

        fresh = []
        latest_otp = None
        for item in parsed:
            prev_time = self.seen.get(item.key)
            if prev_time is not None and item.post_time <= prev_time:
                continue
            self.seen[item.key] = item.post_time
            if item.redacted:
                continue
            fresh.append(item)
            otp = extract_otp(item.title, item.text)
            if otp:
                latest_otp = otp

        if len(self.seen) > self.max_seen:
            # Keep most recent post_time entries
            ordered = sorted(self.seen.items(), key=lambda kv: kv[1], reverse=True)[:self.max_seen]
            self.seen = dict(ordered)

        warn_redacted = has_redacted and not self.redacted_warned
        if warn_redacted:
            self.redacted_warned = True
        return fresh, latest_otp, warn_redacted
