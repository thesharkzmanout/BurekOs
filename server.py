import os
import json
import html
import secrets
import base64
import hmac
import shutil
import urllib.parse
import threading
import time
from pathlib import Path
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

HOME = Path.home() / "burekos-webdrive"
FILES = HOME / "files"
FILES.mkdir(parents=True, exist_ok=True)
PASSFILE = HOME / "password.txt"
PORT = 8081
RESERVE = 20 * 1024 * 1024
LOCK = threading.Lock()

if not PASSFILE.exists():
    PASSFILE.write_text(secrets.token_urlsafe(18))
    PASSFILE.chmod(0o600)

PASSWORD = PASSFILE.read_text().strip()

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>BurekOS WebDrive</title>
<style>
*{box-sizing:border-box}
body{margin:0;background:#0b1020;color:#e7edf8;
font-family:system-ui,-apple-system,sans-serif}
header{background:#131c32;border-bottom:1px solid #293550;
padding:22px 5%}
header h1{margin:0;color:#67e8f9;letter-spacing:2px}
header p{color:#91a3bf;margin:6px 0 0}
main{max-width:950px;margin:30px auto;padding:0 18px}
.card{background:#151f35;border:1px solid #293550;
border-radius:16px;padding:22px;margin-bottom:20px}
h2{margin-top:0;font-size:19px}
button,.btn{background:#0891b2;color:white;border:0;
border-radius:9px;padding:11px 16px;cursor:pointer;
font-weight:600;text-decoration:none;display:inline-block}
button:hover,.btn:hover{background:#0e7490}
button:disabled{opacity:.5;cursor:wait}
.delete{background:#9f293e}
.delete:hover{background:#7f1d35}
input[type=file]{width:100%;padding:15px;border:2px dashed #476080;
border-radius:10px;margin-bottom:14px}
.file{display:flex;justify-content:space-between;align-items:center;
gap:12px;padding:14px 0;border-bottom:1px solid #293550}
.file:last-child{border:0}
.filename{overflow-wrap:anywhere;min-width:0}
.actions{display:flex;gap:7px;flex-wrap:wrap}
.meta{font-size:12px;color:#91a3bf;margin-top:4px}
.small{font-size:13px;color:#91a3bf}
#message{margin-top:12px;overflow-wrap:anywhere}
progress{width:100%;height:15px;margin-top:12px}
.empty{text-align:center;color:#91a3bf;padding:30px}
.storage-bar{height:17px;background:#26344c;border-radius:20px;
overflow:hidden;margin:15px 0}
.storage-fill{height:100%;width:0%;background:#06b6d4;
transition:width .3s}
.storage-numbers{display:flex;justify-content:space-between;
gap:10px;flex-wrap:wrap}
footer{text-align:center;color:#71839f;padding:25px}
@media(max-width:500px){
.file{align-items:flex-start;flex-direction:column}
}
</style>
</head>
<body>
<header>
<h1>BUREKOS</h1>
<p>WebDrive v1.1 · Private Local Storage</p>
</header>
<main>

<section class="card">
<h2>Storage monitor</h2>
<div class="storage-numbers">
<strong id="used">Loading...</strong>
<strong id="free"></strong>
</div>
<div class="storage-bar">
<div class="storage-fill" id="storageFill"></div>
</div>
<div class="small" id="storageDetails"></div>
</section>

<section class="card">
<h2>Upload files</h2>
<input type="file" id="upload" multiple>
<button id="uploadButton" onclick="uploadFiles()">Upload to BurekOS</button>
<progress id="progress" max="100" value="0"></progress>
<div id="message" class="small"></div>
<p class="small">No artificial file-size limit. Available storage determines capacity.</p>
</section>

<section class="card">
<h2>Your files</h2>
<div id="files">Loading...</div>
</section>

</main>
<footer>BurekOS WebDrive v1.1 · Powered by an Android TV box</footer>

<script>
const list=document.getElementById("files");
const message=document.getElementById("message");
let busy=false;

function formatSize(n){
 if(n<1024)return n+" B";
 if(n<1048576)return (n/1024).toFixed(1)+" KB";
 if(n<1073741824)return (n/1048576).toFixed(1)+" MB";
 return (n/1073741824).toFixed(2)+" GB";
}

async function refresh(){
 try{
  const [filesResponse,storageResponse]=await Promise.all([
   fetch("/api/files"),fetch("/api/storage")
  ]);
  if(!filesResponse.ok||!storageResponse.ok)
   throw Error("Could not load storage information");

  const data=await filesResponse.json();
  const storage=await storageResponse.json();

  document.getElementById("used").textContent=
   formatSize(storage.used)+" used";
  document.getElementById("free").textContent=
   formatSize(storage.free)+" free";
  document.getElementById("storageDetails").textContent=
   formatSize(storage.total)+" total · "+
   storage.percent.toFixed(1)+"% used · "+
   data.length+" stored files";
  document.getElementById("storageFill").style.width=
   storage.percent+"%";

  list.replaceChildren();

  if(!data.length){
   const empty=document.createElement("div");
   empty.className="empty";
   empty.textContent="No files uploaded yet.";
   list.appendChild(empty);
   return;
  }

  for(const f of data){
   const row=document.createElement("div");
   row.className="file";

   const info=document.createElement("div");
   info.className="filename";
   const name=document.createElement("strong");
   name.textContent=f.name;
   const meta=document.createElement("div");
   meta.className="meta";
   meta.textContent=formatSize(f.size);
   info.append(name,meta);

   const actions=document.createElement("div");
   actions.className="actions";

   const link=document.createElement("a");
   link.className="btn";
   link.textContent="Download";
   link.href="/download?name="+encodeURIComponent(f.name);

   const del=document.createElement("button");
   del.className="delete";
   del.textContent="Delete";
   del.onclick=()=>deleteFile(f.name);

   actions.append(link,del);
   row.append(info,actions);
   list.appendChild(row);
  }
 }catch(e){
  list.textContent=e.message;
 }
}

async function deleteFile(name){
 if(busy)return;
 if(!confirm("Permanently delete "+name+"?"))return;

 try{
  const response=await fetch(
   "/api/file?name="+encodeURIComponent(name),
   {method:"DELETE"}
  );
  const result=await response.text();
  if(!response.ok)throw Error(result);
  message.textContent="Deleted "+name;
  await refresh();
 }catch(e){
  alert("Delete failed: "+e.message);
 }
}

async function uploadFiles(){
 if(busy)return;
 const input=document.getElementById("upload");
 const selected=Array.from(input.files);
 if(!selected.length){
  message.textContent="Choose files first.";
  return;
 }

 busy=true;
 const button=document.getElementById("uploadButton");
 const progress=document.getElementById("progress");
 button.disabled=true;

 try{
  for(let i=0;i<selected.length;i++){
   const file=selected[i];
   progress.value=0;
   message.textContent=
    "Uploading "+(i+1)+"/"+selected.length+": "+file.name;

   await new Promise((resolve,reject)=>{
    const xhr=new XMLHttpRequest();
    xhr.open("POST","/upload");
    xhr.setRequestHeader("X-Filename",
      encodeURIComponent(file.name));
    xhr.setRequestHeader("Content-Type",
      "application/octet-stream");

    xhr.upload.onprogress=e=>{
     if(e.lengthComputable)
      progress.value=e.loaded/e.total*100;
    };

    xhr.onload=()=>{
     if(xhr.status===200)resolve();
     else reject(Error(xhr.responseText||
       "HTTP "+xhr.status));
    };

    xhr.onerror=()=>reject(Error("Network error"));
    xhr.send(file);
   });

   await refresh();
  }
  message.textContent="All uploads finished successfully.";
  input.value="";
 }catch(e){
  message.textContent="Upload failed: "+e.message;
 }finally{
  busy=false;
  button.disabled=false;
  await refresh();
 }
}

refresh();
setInterval(refresh,5000);
</script>
</body>
</html>"""

def valid_name(name):
    return (
        bool(name)
        and name not in (".", "..")
        and "/" not in name
        and "\\" not in name
        and "\x00" not in name
        and not name.startswith(".burekos-upload-")
        and len(name.encode("utf-8")) <= 240
    )

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def authenticated(self):
        header=self.headers.get("Authorization","")
        if not header.startswith("Basic "):
            return False
        try:
            raw=base64.b64decode(header[6:],validate=True)
            parts=raw.decode("utf-8").split(":",1)
            return (
                len(parts)==2
                and hmac.compare_digest(parts[0],"burekos")
                and hmac.compare_digest(parts[1],PASSWORD)
            )
        except Exception:
            return False

    def send_bytes(self,data,content_type="text/plain",
                   status=200,extra=None):
        self.send_response(status)
        self.send_header("Content-Type",content_type)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        if extra:
            for key,value in extra.items():
                self.send_header(key,value)
        self.end_headers()
        try:
            self.wfile.write(data)
        except (BrokenPipeError,ConnectionResetError):
            pass

    def check_auth(self):
        if self.authenticated():
            return True
        self.send_bytes(
            b"Login required",
            status=401,
            extra={"WWW-Authenticate":
                   'Basic realm="BurekOS"'}
        )
        return False

    def do_GET(self):
        if not self.check_auth():
            return

        url=urllib.parse.urlsplit(self.path)

        if url.path=="/":
            self.send_bytes(
                PAGE.encode(),"text/html; charset=utf-8"
            )

        elif url.path=="/api/storage":
            disk=shutil.disk_usage(FILES)
            info={
                "total":disk.total,
                "used":disk.used,
                "free":disk.free,
                "percent":disk.used/disk.total*100
            }
            self.send_bytes(
                json.dumps(info).encode(),
                "application/json"
            )

        elif url.path=="/api/files":
            items=[]
            for p in FILES.iterdir():
                if p.is_file() and not p.is_symlink():
                    items.append({
                        "name":p.name,
                        "size":p.stat().st_size
                    })
            items.sort(key=lambda x:x["name"].lower())
            self.send_bytes(
                json.dumps(items).encode(),
                "application/json"
            )

        elif url.path=="/download":
            query=urllib.parse.parse_qs(url.query)
            name=query.get("name",[""])[0]

            if not valid_name(name):
                self.send_bytes(b"Invalid filename",status=400)
                return

            target=FILES/name
            if not target.is_file() or target.is_symlink():
                self.send_bytes(b"File not found",status=404)
                return

            self.send_response(200)
            self.send_header(
                "Content-Type","application/octet-stream"
            )
            self.send_header(
                "Content-Length",str(target.stat().st_size)
            )
            self.send_header(
                "Content-Disposition",
                "attachment; filename*=UTF-8''"+
                urllib.parse.quote(name,safe="")
            )
            self.send_header(
                "X-Content-Type-Options","nosniff"
            )
            self.end_headers()

            try:
                with target.open("rb") as f:
                    shutil.copyfileobj(f,self.wfile,1024*1024)
            except (BrokenPipeError,ConnectionResetError):
                pass

        else:
            self.send_bytes(b"Not found",status=404)

    def do_POST(self):
        if not self.check_auth():
            self.close_connection=True
            return

        if urllib.parse.urlsplit(self.path).path!="/upload":
            self.send_bytes(b"Not found",status=404)
            self.close_connection=True
            return

        try:
            length=int(self.headers.get("Content-Length","-1"))
            encoded=self.headers.get("X-Filename","")
            name=urllib.parse.unquote(
                encoded,encoding="utf-8",errors="strict"
            )
        except (ValueError,UnicodeError):
            self.send_bytes(b"Invalid upload",status=400)
            self.close_connection=True
            return

        if length<0 or not valid_name(name):
            self.send_bytes(b"Invalid upload",status=400)
            self.close_connection=True
            return

        target=FILES/name
        temp=FILES/(".burekos-upload-"+secrets.token_hex(12))
        created=False

        try:
            with LOCK:
                if target.exists() or target.is_symlink():
                    raise ValueError("Filename already exists")

                free=shutil.disk_usage(FILES).free
                if length>max(0,free-RESERVE):
                    raise ValueError("Not enough free storage")

                with temp.open("xb") as output:
                    created=True
                    remaining=length
                    while remaining:
                        chunk=self.rfile.read(
                            min(1024*1024,remaining)
                        )
                        if not chunk:
                            raise ValueError("Upload interrupted")
                        output.write(chunk)
                        remaining-=len(chunk)

                if target.exists() or target.is_symlink():
                    raise ValueError("Filename already exists")

                os.rename(temp,target)
                created=False

            self.send_bytes(b"Uploaded")

        except (ValueError,OSError) as e:
            self.send_bytes(
                str(e).encode("utf-8",errors="replace"),
                status=400
            )
            self.close_connection=True

        finally:
            if created:
                try:
                    temp.unlink()
                except OSError:
                    pass

    def do_DELETE(self):
        if not self.check_auth():
            return

        url=urllib.parse.urlsplit(self.path)
        if url.path!="/api/file":
            self.send_bytes(b"Not found",status=404)
            return

        query=urllib.parse.parse_qs(url.query)
        name=query.get("name",[""])[0]

        if not valid_name(name):
            self.send_bytes(b"Invalid filename",status=400)
            return

        with LOCK:
            target=FILES/name
            if not target.is_file() or target.is_symlink():
                self.send_bytes(b"File not found",status=404)
                return

            try:
                target.unlink()
            except OSError as e:
                self.send_bytes(str(e).encode(),status=500)
                return

        self.send_bytes(b"Deleted")

    def log_message(self,fmt,*args):
        print("%s - %s" % (
            self.address_string(),fmt % args
        ),flush=True)

class Server(ThreadingHTTPServer):
    daemon_threads=True

print("===================================")
print(" BUREKOS WEBDRIVE v1.1")
print("===================================")
print(" URL: http://<device-ip>:8081")
print(" Username: burekos")
print(" Password: stored in "+str(PASSFILE))
print(" Files: "+str(FILES))
print("===================================")
print(" Press Ctrl+C to stop.")
Server(("0.0.0.0",PORT),Handler).serve_forever()