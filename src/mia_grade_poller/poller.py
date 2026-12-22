"""Watch myITS Academics grades and notify when a course's grade changes.

Uses the login session from Chrome's Default profile.
"""
import hashlib
import json
import os
import sqlite3
import subprocess
import time
from pathlib import Path

import requests
import secretstorage
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

HOST = "mia.its.ac.id"
URL = f"https://{HOST}/api/penilaian/transkrip/daftar-nilai"
COOKIES = Path.home() / ".config/google-chrome/Default/Cookies"
STATE = Path.home() / ".local/state/mia-grade-poller.json"
INTERVAL = 600  # must stay under 1 hour: each request renews the 1-hour session
UNGRADED = ["-", 0]


class LoggedOut(Exception):
    pass


def chrome_session():
    items = secretstorage.search_items(secretstorage.dbus_init(), {"application": "chrome"})
    password = next(items).get_secret()
    key = hashlib.pbkdf2_hmac("sha1", password, b"saltysalt", 1, 16)
    db = sqlite3.connect(f"file:{COOKIES}?mode=ro", uri=True)
    rows = db.execute("SELECT name, encrypted_value FROM cookies WHERE host_key = ?", (HOST,)).fetchall()
    db.close()

    session = requests.Session()
    for name, value in rows:
        aes = Cipher(algorithms.AES(key), modes.CBC(b" " * 16)).decryptor()
        plain = aes.update(value[3:]) + aes.finalize()
        # Chrome prepends a 32-byte SHA-256 of the host and appends PKCS#7 padding.
        session.cookies.set(name, plain[32:-plain[-1]].decode(), domain=HOST)
    return session


def fetch(session):
    response = session.get(URL, timeout=30)
    if response.status_code == 401:
        raise LoggedOut
    response.raise_for_status()
    courses = response.json()["data"]["transkrip"]
    if not courses:
        raise ValueError("empty transcript")
    return {
        f"{c['id_smt']}/{c['id_mk']}": {
            "name": f"{c['nama']} ({c['kode_mk'].strip()})",
            "grade": [c["nilai_huruf"], c["nilai_angka"]],
        }
        for c in courses
    }


def changes(old, new):
    lines = []
    for key in old | new:
        before = old[key]["grade"] if key in old else UNGRADED
        after = new[key]["grade"] if key in new else UNGRADED
        if before != after:
            name = (new.get(key) or old[key])["name"]
            lines.append(f"{name}: {before[0]} ({before[1]}) → {after[0]} ({after[1]})")
    return lines


def log(message):
    print(time.strftime("%F %T"), message, flush=True)


def notify(title, body):
    log(f"{title}: {body}")
    subprocess.run(
        ["gdbus", "call", "--session", "--dest", "org.freedesktop.Notifications",
         "--object-path", "/org/freedesktop/Notifications",
         "--method", "org.freedesktop.Notifications.Notify", "--",
         "mia-grade-poller", "0", "", json.dumps(title), json.dumps(body, ensure_ascii=False), "[]", "{}", "0"],
        stdout=subprocess.DEVNULL,
    )


def save(grades):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(grades, f, ensure_ascii=False, indent=1)
    tmp.replace(STATE)


def poll():
    old = json.loads(STATE.read_text()) if STATE.exists() else None
    session = chrome_session()
    logged_out = False
    while True:
        try:
            try:
                new = fetch(session)
            except LoggedOut:
                session = chrome_session()
                new = fetch(session)
            logged_out = False
            if old is None:
                log(f"watching {len(new)} courses")
            else:
                found = changes(old, new)
                for line in found:
                    notify("Grade changed", line)
                if not found:
                    log("no change")
            save(new)
            old = new
        except LoggedOut:
            if not logged_out:
                notify("MIA session expired", f"Open https://{HOST}/penilaian/ in Chrome to log in again")
            logged_out = True
        except (requests.RequestException, sqlite3.Error, ValueError, KeyError) as error:
            log(f"check failed, will retry: {error!r}")
        time.sleep(INTERVAL)


def main():
    try:
        poll()
    except KeyboardInterrupt:
        pass
