import base64
import hmac
import html
import os
import secrets
import shutil
import threading
import urllib.parse
from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn

ROOT = Path.home() / "burekos-webdrive"
FILES = ROOT / "files"
PASSWORD = (ROOT / "password.txt").read_text().strip()
PORT = 8082
LOCK = threading.Lock()
TOKEN = secrets.token_urlsafe(24)
RESERVE = 20 * 1024 * 1024

def safe_name(name):
    return (bool(name) and name not in (".", "..")
            and "/" not in name and "\\" not in name
            and "\x00" not in name
            and not name.startswith(".burekos-upload-")
            and len(name.encode("utf-8")) <= 240)

def size(n):
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return "%.1f %s" % (n, unit)
        n /= 1024

def esc(value):
    return html.escape(str(value), quote=True)

def page(message=""):
    disk = shutil.disk_usage(FILES)
    percent = disk.used * 100 // disk.total
    items = sorted(
        (p for p in FILES.iterdir()
         if p.is_file() and not p.is_symlink()
         and not p.name.startswith(".burekos-upload-")),
        key=lambda p: p.name.lower()
    )

    rows = []
    for p in items:
        name = p.name
        encoded = urllib.parse.quote(name, safe="")
        rows.append(
            '<tr><td>%s</td><td>%s</td>'
            '<td><a href="/download?name=%s">Download</a></td>'
            '<td><form method="POST" action="/delete">'
            '<input type="hidden" name="token" value="%s">'
            '<input type="hidden" name="name" value="%s">'
            '<input type="submit" value="Delete"></form></td></tr>'
            % (esc(name), size(p.stat().st_size),
               esc(encoded), esc(TOKEN), esc(name))
        )

    return ('''<!DOCTYPE HTML PUBLIC "-//W3C//DTD HTML 4.01 Transitional//EN"
"http://www.w3.org/TR/html4/loose.dtd">
<html>
<head>
<title>BurekOS Classic File Manager</title>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8">
<style type="text/css">
body { background:#d4d0c8; color:#000; font-family:Arial,sans-serif;
font-size:13px; margin:20px; }
h1 { background:#164b91; color:white; padding:12px; font-size:21px; }
fieldset { background:#f1f1f1; margin-bottom:15px; padding:12px; }
legend { font-weight:bold; }
table { border-collapse:collapse; background:white; width:100%%; }
th { background:#b7c9e4; text-align:left; }
td,th { border:1px solid #888; padding:7px; }
input { font-family:Arial,sans-serif; }
.bar { width:100%%; background:white; border:1px solid #666; }
.fill { background:#2866b1; width:%d%%; height:18px; }
.notice { color:#164b91; font-weight:bold; }
small { color:#444; }
</style>
</head>
<body>
<h1>BurekOS Classic WebDrive</h1>
<p>Welcome to your personal file server.</p>
<p class="notice">%s</p>
<fieldset>
<legend>Disk Storage</legend>
<p>Used: %s &nbsp; Free: %s &nbsp; Total: %s</p>
<div class="bar"><div class="fill">&nbsp;</div></div>
<p>%d%% used</p>
<p><a href="/">Refresh storage information</a></p>
</fieldset>
<fieldset>
<legend>Upload a File</legend>
<form action="/upload" method="POST" enctype="multipart/form-data">
<input type="hidden" name="token" value="%s">
<p><input type="file" name="file"></p>
<p><input type="submit" value="Upload File"></p>
</form>
<small>Uploads are limited by available disk space, not a fixed file-size cap.</small>
</fieldset>
<fieldset>
<legend>Stored Files (%d)</legend>
<table>
<tr><th>Filename</th><th>Size</th><th>Download</th><th>Delete</th></tr>
%s
</table>
</fieldset>
<p><small>BurekOS Classic Edition - Compatible HTML 4 interface</small></p>
</body></html>'''
        % (percent, esc(message), size(disk.used),
           size(disk.free), size(disk.total),
           percent, esc(TOKEN), len(items), "".join(rows))
    ).encode("utf-8")

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"

    def respond(self, data, status=200, mime="text/html; charset=utf-8",
                extra=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def authorized(self):
        header = self.headers.get("Authorization", "")
        try:
            if not header.startswith("Basic "):
                raise ValueError()
            raw = base64.b64decode(header[6:]).decode("utf-8")
            user, password = raw.split(":", 1)
            if hmac.compare_digest(user, "burekos") and \
               hmac.compare_digest(password, PASSWORD):
                return True
        except Exception:
            pass
        self.respond(b"Login required", 401, "text/plain",
                     {"WWW-Authenticate": 'Basic realm="BurekOS Classic"'})
        return False

    def do_GET(self):
        if not self.authorized():
            return
        url = urllib.parse.urlsplit(self.path)
        if url.path == "/":
            self.respond(page())
        elif url.path == "/download":
            name = urllib.parse.parse_qs(url.query).get("name", [""])[0]
            if not safe_name(name):
                self.respond(b"Invalid filename", 400, "text/plain")
                return
            target = FILES / name
            if not target.is_file() or target.is_symlink():
                self.respond(b"File not found", 404, "text/plain")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(target.stat().st_size))
            self.send_header("Content-Disposition",
                "attachment; filename*=UTF-8''" +
                urllib.parse.quote(name, safe=""))
            self.end_headers()
            try:
                with target.open("rb") as f:
                    shutil.copyfileobj(f, self.wfile, 65536)
            except (BrokenPipeError, ConnectionResetError):
                pass
        else:
            self.respond(b"Not found", 404, "text/plain")

    def do_POST(self):
        if not self.authorized():
            return
        url = urllib.parse.urlsplit(self.path)
        try:
            length = int(self.headers.get("Content-Length", "-1"))
            if length < 0:
                raise ValueError("Missing content length")

            if url.path == "/delete":
                if length > 8192:
                    raise ValueError("Form too large")
                form = urllib.parse.parse_qs(
                    self.rfile.read(length).decode("utf-8"))
                token = form.get("token", [""])[0]
                name = form.get("name", [""])[0]
                if not hmac.compare_digest(token, TOKEN):
                    raise ValueError("Invalid form token")
                if not safe_name(name):
                    raise ValueError("Invalid filename")
                with LOCK:
                    target = FILES / name
                    if not target.is_file() or target.is_symlink():
                        raise ValueError("File not found")
                    target.unlink()
                self.respond(page("Deleted: " + name))
                return

            if url.path == "/upload":
                self.upload(length)
                return

            self.respond(b"Not found", 404, "text/plain")
        except (ValueError, OSError) as e:
            self.respond(page("Error: " + str(e)), 400)

    def upload(self, length):
        content_type = self.headers.get("Content-Type", "")
        kind, params = self.parse_header(content_type)
        if kind.lower() != "multipart/form-data":
            raise ValueError("Expected multipart form")
        boundary = params.get("boundary", "").encode("ascii")
        if not boundary or len(boundary) > 200:
            raise ValueError("Invalid upload boundary")

        remaining = length

        def read(n):
            nonlocal remaining
            n = min(n, remaining)
            data = self.rfile.read(n)
            remaining -= len(data)
            return data

        def readline(limit=8192):
            result = bytearray()
            while remaining and len(result) < limit:
                c = read(1)
                if not c:
                    break
                result.extend(c)
                if c == b"\n":
                    return bytes(result)
            raise ValueError("Invalid multipart header")

        def headers():
            result = {}
            while True:
                line = readline()
                if line in (b"\r\n", b"\n"):
                    return result
                if b":" not in line:
                    raise ValueError("Invalid multipart header")
                key, value = line.split(b":", 1)
                result[key.decode("ascii").lower()] = value.strip().decode(
                    "latin-1")

        first = readline()
        if first.strip() != b"--" + boundary:
            raise ValueError("Invalid multipart body")

        h = headers()
        disposition = h.get("content-disposition", "")
        _, args = self.parse_header(disposition)
        if args.get("name") != "token":
            raise ValueError("Missing form token")
        supplied = readline().rstrip(b"\r\n").decode("ascii")
        if not hmac.compare_digest(supplied, TOKEN):
            raise ValueError("Invalid form token")
        if readline().strip() != b"--" + boundary:
            raise ValueError("Invalid multipart structure")

        h = headers()
        disposition = h.get("content-disposition", "")
        _, args = self.parse_header(disposition)
        if args.get("name") != "file":
            raise ValueError("Missing file field")
        name = args.get("filename", "")
        if not safe_name(name):
            raise ValueError("Invalid filename")

        marker = b"\r\n--" + boundary
        temp = FILES / (".burekos-upload-" + secrets.token_hex(12))
        target = FILES / name

        with LOCK:
            if target.exists() or target.is_symlink():
                raise ValueError("Filename already exists")
            if length > max(0, shutil.disk_usage(FILES).free - RESERVE):
                raise ValueError("Not enough free space")

            try:
                with temp.open("xb") as output:
                    buffer = b""
                    found = False
                    while remaining:
                        buffer += read(min(65536, remaining))
                        pos = buffer.find(marker)
                        if pos >= 0:
                            output.write(buffer[:pos])
                            found = True
                            break
                        keep = len(marker) + 4
                        if len(buffer) > keep:
                            output.write(buffer[:-keep])
                            buffer = buffer[-keep:]
                    if not found:
                        raise ValueError("Upload interrupted")

                if target.exists() or target.is_symlink():
                    raise ValueError("Filename already exists")
                os.rename(temp, target)
            finally:
                if temp.exists():
                    temp.unlink()

        self.respond(page("Uploaded: " + name))

    def parse_header(self, value):
        from email.message import Message
        m = Message()
        m["Content-Type"] = value
        return (m.get_content_type() if "multipart/" in value else
                value.split(";", 1)[0].strip(),
                dict(m.get_params(header="content-type")[1:] or []))

class Server(ThreadingMixIn, HTTPServer):
    daemon_threads = True

print("BurekOS Classic running at http://<device-ip>:8082")
print("Username: burekos")
print("Uses your existing WebDrive password and files.")
print("Press Ctrl+C to stop.")
Server(("0.0.0.0", PORT), Handler).serve_forever()