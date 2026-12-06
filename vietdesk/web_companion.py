"""Opt-in phone remote over an ADB reverse tunnel on loopback."""

from contextlib import suppress
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import secrets
import subprocess
import threading
import time
from urllib.parse import unquote

from .actions import sanitize_local_filename, valid_image_bytes


MACRO_SHORTCUTS = {
    "copy", "paste", "undo", "alt_tab", "snip",
    "slide_start", "slide_black",
    "vscode_quick", "vscode_cmd", "vscode_term", "vscode_fmt",
}
COMMANDS = {
    "mute", "mic", "play", "previous", "next", "desktop_left", "desktop_right",
    "lock", "slide_back", "slide_next", "click", "right_click", "move", "scroll",
    "laser", "text",
} | MACRO_SHORTCUTS
CONNECT_TIMEOUT = 90
SESSION_TIMEOUT = 1800
BODY_LIMIT = 16384
UPLOAD_LIMIT = 25 * 1024 * 1024
DRAIN_LIMIT = 65536

PAGE = """<!doctype html><html lang="vi"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>VietDesk · Điều khiển Windows v2</title>
<style>
:root{color-scheme:dark;font:16px system-ui;background:#101211;color:#f5f7f5;accent-color:#6de69b}
body{max-width:560px;margin:auto;padding:14px}
section{background:#181b19;padding:14px;margin:12px 0;border-radius:10px}
button,select,textarea,input{font:inherit;padding:10px;margin:3px;border-radius:6px}
button{background:#222823;color:#f5f7f5;border:1px solid #343d37;cursor:pointer}
button:active{background:#6de69b;color:#102318}
:focus-visible{outline:2px solid #6de69b;outline-offset:2px}
h1{font-size:1.35rem;margin:4px 0}h2{font-size:1.02rem;margin:0 0 8px;color:#6de69b}
.hint{font-size:.85rem;color:#b4bdb7;margin:4px 0 8px}
#pad{height:175px;touch-action:none;user-select:none;border:1px solid #526358;
display:grid;place-items:center;border-radius:8px;color:#6de69b;text-align:center;padding:8px}
textarea{box-sizing:border-box;width:100%}
[hidden]{display:none!important}
</style>
<h1>VietDesk · Phụ kiện Web v2</h1><p id="status" role="status">Đang xác thực…</p>
<main hidden>
<section><h2>Âm thanh & Hệ thống</h2>
<button data-action="mute">Loa</button><button data-action="mic">Mic</button>
<button data-action="previous">Bài trước</button><button data-action="play">Phát / Dừng</button>
<button data-action="next">Bài sau</button>
<button data-action="desktop_left">Desktop trái</button><button data-action="desktop_right">Desktop phải</button>
<button data-action="lock">Khóa Windows</button></section>

<section><h2>Phím tắt nhanh theo Hồ sơ</h2>
<label>Hồ sơ <select id="profile">
<option value="general">Chung (Văn phòng)</option>
<option value="present">Thuyết trình (Slide)</option>
<option value="vscode">Lập trình (VS Code)</option>
</select></label>
<div id="grp-general">
<button data-action="copy">Sao chép</button><button data-action="paste">Dán</button>
<button data-action="undo">Hoàn tác</button><button data-action="alt_tab">Alt + Tab</button>
<button data-action="snip">Chụp vùng PC</button></div>
<div id="grp-present" hidden>
<button data-action="slide_start">Chiếu F5</button><button data-action="slide_back">Lùi slide</button>
<button data-action="slide_next">Tiến slide</button><button data-action="slide_black">Màn đen (B)</button>
<button id="timer">Bắt đầu đếm giờ</button></div>
<div id="grp-vscode" hidden>
<button data-action="vscode_quick">Mở tệp (Ctrl+P)</button>
<button data-action="vscode_cmd">Lệnh (Ctrl+Shift+P)</button>
<button data-action="vscode_term">Terminal (Ctrl+`)</button>
<button data-action="vscode_fmt">Định dạng code</button></div></section>

<section><h2>Bàn rê Đa điểm & Bút Laser</h2>
<label>Chế độ <select id="mode"><option value="move">Chuột đa điểm</option>
<option value="laser">Bút laser thuyết trình</option></select></label>
<p class="hint">1 ngón: di/nhấp trái · 2 ngón: nhấp phải / kéo cuộn trang · 3 ngón: vuốt đổi Desktop</p>
<div id="pad">Rê ngón tay ở đây</div>
<button data-action="click">Nhấp trái</button><button data-action="right_click">Nhấp phải</button></section>

<section><h2>Chụp / Gửi ảnh trực tiếp lên PC</h2>
<p class="hint">Ảnh gửi lên sẽ lưu vào Pictures/VietDesk và nạp thẳng vào Clipboard Windows (Ctrl+V).</p>
<input id="cam" type="file" accept="image/png,image/jpeg,image/webp" capture="environment">
<button id="upload-btn">Gửi ảnh lên PC</button></section>

<section><h2>Gửi văn bản vào clipboard Windows</h2>
<textarea id="text" rows="3" maxlength="3000" aria-label="Văn bản gửi"></textarea>
<button id="send">Gửi văn bản</button></section>
</main>
<script>
const status = document.getElementById('status');
const main = document.querySelector('main');
const post = (url, body) => fetch(url, {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
async function command(action, value=null) {
  try {
    const result = await post('/command', {action, value});
    if (result.status === 403) { status.textContent='Phiên đã đóng. Mở lại Phụ kiện Web trên VietDesk.'; main.hidden=true; }
    else if (!result.ok) status.textContent='Thao tác chưa được nhận. Hãy thử lại.';
    else if (action === 'text') status.textContent='Đã gửi văn bản tới Windows.';
  } catch { status.textContent='Đã mất kết nối với VietDesk.'; }
}
async function connect() {
  const token=location.hash.slice(1);
  history.replaceState(null,'','/');
  try {
    const reply=token ? await post('/redeem',{token}) : await fetch('/session');
    main.hidden=!reply.ok;
    status.textContent=reply.ok?'Đã kết nối với VietDesk.':'Mã đã hết hạn. Mở lại Phụ kiện Web trên VietDesk.';
  } catch { status.textContent='Đã mất kết nối với VietDesk.'; }
}
document.querySelectorAll('[data-action]').forEach(button => button.onclick=() => {
  if (button.dataset.action !== 'lock' || confirm('Khóa máy tính Windows?')) command(button.dataset.action);
});
const profileSel=document.getElementById('profile');
profileSel.onchange=()=>{
  ['general','present','vscode'].forEach(k=>{document.getElementById('grp-'+k).hidden=(profileSel.value!==k);});
};
document.getElementById('send').onclick=()=>command('text',document.getElementById('text').value);
document.getElementById('upload-btn').onclick=async()=>{
  const file=document.getElementById('cam').files[0];
  if(!file){status.textContent='Hãy chụp hoặc chọn một ảnh trước.';return;}
  status.textContent='Đang gửi ảnh lên máy tính…';
  try{
    const res=await fetch('/upload',{method:'POST',headers:{'Content-Type':'application/octet-stream','X-File-Name':encodeURIComponent(file.name||'camera.jpg')},body:file});
    if(res.status===403){status.textContent='Phiên đã đóng.';main.hidden=true;}
    else if(res.status===413){status.textContent='Ảnh vượt giới hạn 25 MB.';}
    else if(!res.ok){status.textContent='Định dạng ảnh chưa được hỗ trợ (chỉ PNG/JPEG/WebP).';}
    else{status.textContent='Đã lưu ảnh & chép vào Clipboard Windows (Ctrl+V để dán).';}
  }catch{status.textContent='Không gửi được ảnh tới VietDesk.';}
};
let started=0;
const timer=document.getElementById('timer');
timer.onclick=()=>{started=started?0:Date.now();timer.textContent=started?'00:00 · Dừng':'Bắt đầu đếm giờ';};
setInterval(()=>{if(started){const s=Math.floor((Date.now()-started)/1000);timer.textContent=
  String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0')+' · Dừng';}},500);

const pad=document.getElementById('pad');
const pts=new Map();
let maxTouches=0,downAt=0,moved=false,lastSent=0,swipe3Done=false;
pad.onpointerdown=e=>{
  pad.setPointerCapture(e.pointerId);
  pts.set(e.pointerId,{x:e.clientX,y:e.clientY,sx:e.clientX,sy:e.clientY});
  if(pts.size===1){maxTouches=1;downAt=performance.now();moved=false;swipe3Done=false;}
  else if(pts.size>maxTouches){maxTouches=pts.size;}
};
pad.onpointermove=e=>{
  const p=pts.get(e.pointerId);
  if(!p) return;
  const dx=e.clientX-p.x, dy=e.clientY-p.y;
  if(Math.hypot(e.clientX-p.sx,e.clientY-p.sy)>8) moved=true;
  p.x=e.clientX; p.y=e.clientY;
  if(performance.now()-lastSent<38) return;
  if(pts.size===1 && maxTouches===1){
    lastSent=performance.now();
    if(document.getElementById('mode').value==='laser'){
      const b=pad.getBoundingClientRect();
      command('laser',[Math.max(0,Math.min(1,(e.clientX-b.left)/b.width)),Math.max(0,Math.min(1,(e.clientY-b.top)/b.height))]);
    } else if(dx||dy) {
      command('move',[Math.max(-200,Math.min(200,dx)),Math.max(-200,Math.min(200,dy))]);
    }
  } else if(pts.size===2 && maxTouches===2){
    lastSent=performance.now();
    if(Math.abs(dx)>1 || Math.abs(dy)>1){
      command('scroll',[Math.max(-240,Math.min(240,dx)),Math.max(-240,Math.min(240,dy))]);
    }
  } else if(pts.size===3 && !swipe3Done){
    const totalDx=e.clientX-p.sx;
    if(Math.abs(totalDx)>55){
      swipe3Done=true;
      command(totalDx<0?'desktop_right':'desktop_left');
    }
  }
};
const finishPointer=e=>{
  pts.delete(e.pointerId);
  if(pts.size===0 && !moved && performance.now()-downAt<280){
    if(maxTouches===1 && document.getElementById('mode').value!=='laser') command('click');
    else if(maxTouches===2) command('right_click');
  }
};
pad.onpointerup=finishPointer;
pad.onpointercancel=finishPointer;
connect();
</script></html>""".encode()


def _finite_pair(value, low, high):
    return (isinstance(value, list) and len(value) == 2
            and all(type(n) in (int, float) and math.isfinite(n) and low <= n <= high for n in value))


def valid_command(body):
    if not isinstance(body, dict):
        return None
    action, value = body.get("action"), body.get("value")
    if not isinstance(action, str) or action not in COMMANDS:
        return None
    if action == "text":
        return (action, value) if isinstance(value, str) and 0 < len(value) <= 3000 and "\0" not in value else None
    if action in ("laser", "move", "scroll"):
        bounds = {"laser": (0, 1), "move": (-200, 200), "scroll": (-240, 240)}[action]
        return (action, tuple(value)) if _finite_pair(value, *bounds) else None
    return (action, None) if value is None else None


class _Handler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(3)
        super().setup()

    def log_message(self, *_):
        pass

    def _drain_unread(self, length):
        if 0 < length <= DRAIN_LIMIT:
            with suppress(OSError):
                self.rfile.read(length)
        elif length > DRAIN_LIMIT:
            self.close_connection = True

    def _reply(self, code, body=b"", cookie=None):
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'unsafe-inline'; "
                         "style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'")
        if body:
            self.send_header("Content-Type", "text/html; charset=utf-8")
        if cookie:
            self.send_header("Set-Cookie", f"vietdesk={cookie}; HttpOnly; SameSite=Strict; Path=/")
        if self.close_connection:
            self.send_header("Connection", "close")
        self.end_headers()
        if body:
            self.wfile.write(body)

    def _valid_host(self):
        headers = self.headers.get_all("Host", [])
        return headers == [self.server.companion.host]

    def _cookie(self):
        try:
            item = SimpleCookie(self.headers.get("Cookie", "")).get("vietdesk")
            return item.value if item else ""
        except CookieError:
            return ""

    def do_GET(self):
        if not self._valid_host():
            self._reply(HTTPStatus.FORBIDDEN)
        elif self.path == "/":
            self._reply(HTTPStatus.OK, PAGE)
        elif self.path == "/session":
            ok = self.server.companion.authorized(self._cookie())
            self._reply(HTTPStatus.NO_CONTENT if ok else HTTPStatus.FORBIDDEN)
        else:
            self._reply(HTTPStatus.NOT_FOUND)

    def _handle_upload(self, companion, length):
        if not companion.authorized(self._cookie()):
            self._drain_unread(length)
            self._reply(HTTPStatus.FORBIDDEN)
            return
        if length <= 0:
            self._reply(HTTPStatus.BAD_REQUEST)
            return
        if length > UPLOAD_LIMIT:
            self._drain_unread(length)
            self._reply(HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
        try:
            raw = self.rfile.read(length)
        except OSError:
            self._reply(HTTPStatus.BAD_REQUEST)
            return
        ext = valid_image_bytes(raw)
        if ext is None:
            self._reply(HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return
        raw_hint = unquote(self.headers.get("X-File-Name", ""))[:160]
        stem = ""
        if raw_hint:
            with suppress(ValueError):
                cleaned = sanitize_local_filename(raw_hint)
                stem = cleaned.rsplit(".", 1)[0][:80]
        stamp = int(time.time() * 1000)
        filename = f"{stem}-{stamp}{ext}" if stem else f"PhoneCam-{stamp}{ext}"
        if not companion.dispatch_upload(self._cookie(), filename, raw):
            self._reply(HTTPStatus.TOO_MANY_REQUESTS)
        else:
            self._reply(HTTPStatus.NO_CONTENT)

    def do_POST(self):
        companion = self.server.companion
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self.close_connection = True
            self._reply(HTTPStatus.BAD_REQUEST)
            return
        if not self._valid_host() or self.headers.get_all("Origin", []) != [companion.origin]:
            self._drain_unread(length)
            self._reply(HTTPStatus.FORBIDDEN)
            return
        if self.path == "/upload":
            self._handle_upload(companion, length)
            return
        if not 0 < length <= BODY_LIMIT or self.headers.get_content_type() != "application/json":
            self._drain_unread(length)
            self._reply(HTTPStatus.BAD_REQUEST)
            return
        try:
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError
        except (OSError, ValueError, RecursionError):
            self._reply(HTTPStatus.BAD_REQUEST)
            return
        if self.path == "/redeem":
            cookie = companion.redeem(body.get("token"))
            self._reply(HTTPStatus.NO_CONTENT if cookie else HTTPStatus.FORBIDDEN, cookie=cookie)
        elif self.path == "/command":
            command = valid_command(body)
            if not companion.authorized(self._cookie()):
                self._reply(HTTPStatus.FORBIDDEN)
            elif command is None:
                self._reply(HTTPStatus.BAD_REQUEST)
            elif not companion.dispatch(self._cookie(), command):
                self._reply(HTTPStatus.TOO_MANY_REQUESTS)
            else:
                self._reply(HTTPStatus.NO_CONTENT)
        else:
            self._reply(HTTPStatus.NOT_FOUND)


class WebCompanion:
    def __init__(self, adb, serial, notify):
        self.adb, self.serial, self.notify = adb, serial, notify
        self.token = secrets.token_urlsafe(24)
        self.cookie = ""
        self.lock = threading.Lock()
        self.deadline = time.monotonic() + CONNECT_TIMEOUT
        self.last_command = 0.0
        self.last_upload = 0.0
        self.closed = False
        self.http = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.http.companion = self
        self.remote = None
        try:
            port = int(adb.run("reverse", "--no-rebind", "tcp:0",
                               f"tcp:{self.http.server_port}", serial=serial, timeout=5))
            if not 0 < port <= 65535:
                raise ValueError
            self.remote = f"tcp:{port}"
            self.host = f"127.0.0.1:{port}"
            self.origin = "http://" + self.host
            self.thread = threading.Thread(target=self.http.serve_forever, kwargs={"poll_interval": 0.1},
                                           name="vietdesk-web", daemon=True)
            self.thread.start()
        except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
            self.http.server_close()
            self._remove_tunnel()
            raise RuntimeError("ADB chưa mở được đường hầm Phụ kiện Web trên điện thoại.") from error

    def _valid(self, candidate):
        return (not self.closed and time.monotonic() < self.deadline and bool(self.cookie)
                and isinstance(candidate, str) and candidate.isascii()
                and secrets.compare_digest(candidate, self.cookie))

    def authorized(self, candidate):
        with self.lock:
            return self._valid(candidate)

    def redeem(self, token):
        with self.lock:
            if (self.closed or time.monotonic() >= self.deadline or not self.token or not isinstance(token, str)
                    or not token.isascii() or not secrets.compare_digest(token, self.token)):
                return None
            self.token = ""
            self.cookie = secrets.token_urlsafe(24)
            self.deadline = time.monotonic() + SESSION_TIMEOUT
            return self.cookie

    def dispatch(self, cookie, command):
        with self.lock:
            now = time.monotonic()
            if not self._valid(cookie) or now - self.last_command < 0.025:
                return False
            self.last_command = now
            self.notify(self, command)
            return True

    def dispatch_upload(self, cookie, filename, raw):
        with self.lock:
            now = time.monotonic()
            if not self._valid(cookie) or now - self.last_upload < 0.25:
                return False
            self.last_upload = now
            self.notify(self, ("image_upload", (filename, raw)))
            return True

    def invitation(self):
        with self.lock:
            return self.origin + "/#" + self.token if self.token and not self.closed else None

    def expired(self):
        with self.lock:
            return time.monotonic() >= self.deadline

    def deactivate(self):
        with self.lock:
            self.closed = True
            self.token = self.cookie = ""

    def _remove_tunnel(self):
        if self.remote:
            with suppress(OSError, RuntimeError, subprocess.TimeoutExpired):
                self.adb.run("reverse", "--remove", self.remote, serial=self.serial, timeout=3)
            self.remote = None

    def close(self):
        self.deactivate()
        self.http.shutdown()
        self.http.server_close()
        self._remove_tunnel()
