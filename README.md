# BurekOS WebDrive

A small, browser-based **HTTP file server** for low-powered Linux devices, including old Android TV boxes running Termux. Uses the Python standard library, with no third-party Python dependencies.

> **LAN use only.** BurekOS uses HTTP Basic authentication without TLS. Credentials and files are not encrypted in transit. Do not expose it to the public internet or forward its ports.

## Features

- Upload, download, list, and delete files through a web browser
- Storage usage and available-space reporting
- Streamed uploads, subject to available disk space
- Modern interface on port **8081**
- Separate HTML 4 / HTTP 1.0-oriented classic interface on port **8082**, intended for older browsers (compatibility not guaranteed)
- Shared storage folder and login for both interfaces

## Requirements

- Linux or Termux with Python 3 (tested by the author on an Android 7.1.2 TV box with Termux)
- A browser on the same trusted local network

## Quick start

```sh
mkdir -p ~/burekos-webdrive
cp server.py legacy.py ~/burekos-webdrive/
python3 ~/burekos-webdrive/server.py
```

Open `http://DEVICE_IP:8081` from another device on the LAN. Username: `burekos`. On first start, the server creates a random password in `~/burekos-webdrive/password.txt` with restricted permissions. Read it locally with `cat ~/burekos-webdrive/password.txt` and keep it private.

To run the optional classic interface in another terminal:

```sh
python3 ~/burekos-webdrive/legacy.py
```

Open `http://DEVICE_IP:8082`. Start the modern server once before starting the classic server so the password file exists.

Files are stored under `~/burekos-webdrive/files/`. Neither this directory nor `password.txt` should be committed to Git.

## Keep running after SSH disconnects

```sh
tmux new -s burekos
python3 ~/burekos-webdrive/server.py
```

Detach with **Ctrl+B**, then **D**. Reattach using `tmux attach -t burekos`. This does not guarantee persistence across device reboots or Android process termination.

## Notes and limitations

- This is **not FTP**; it is an HTTP file manager.
- The classic interface is experimental and has not been verified across every legacy browser.
- Both servers bind to all interfaces; use only on a trusted LAN and firewall/restrict access where possible.
- There is no TLS, multi-user access control, or automatic backup.
- File names must be unique; uploads do not intentionally overwrite existing files.
- The default storage path is based on the current user's home directory.

## Security

Do not upload secrets or expose this service to untrusted networks. Rotate any password that has been pasted into logs or chats: stop both servers, replace the contents of `password.txt` with a new strong random password, then restart both servers. Existing passwords are read at startup.

## License

No license has been selected yet. The author should add one before inviting reuse or redistribution.