"""Watch products.csv (and picks.csv). When the owner saves a change: rebuild the site, run the tests, publish it.

Runs in the background, started at logon by the Windows scheduled task "Snsaarogya site auto-update"
(install_autoupdate.ps1). It publishes only when build and tests pass. Each result goes to UPDATE-STATUS.txt next to
the CSV and to a Windows notification; the full output goes to autoupdate.log. A broken file is not retried until it is
saved again. Only one copy runs at a time.
"""
import datetime
import hashlib
import msvcrt
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WATCHED = [HERE / "products.csv", HERE / "picks.csv"]
STATE, STATUS, LOG, LOCK = (HERE / n for n in (".autoupdate-state", "UPDATE-STATUS.txt", "autoupdate.log",
                                               ".autoupdate.lock"))
PY = Path(sys.executable).with_name("python.exe")        # console python for the steps, even when we run as pythonw
NO_WINDOW = subprocess.CREATE_NO_WINDOW
STEPS = [("build", ["build.py"], 900), ("checks", ["-m", "pytest", "-q", "-x"], 900), ("publish", ["deploy.py"], 900)]
QUIET_SECONDS = 5                                        # wait until the file stops changing (Excel saves in steps)


def fingerprint():
    h = hashlib.sha256()
    for f in WATCHED:
        h.update(f.read_bytes() if f.exists() else b"-")
    return h.hexdigest()


def log(text):
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"[{datetime.datetime.now():%Y-%m-%d %H:%M:%S}] {text}\n")


def notify(title, text):
    """A Windows notification (tray balloon); best effort, never blocks the watcher."""
    esc = lambda s: s.replace("'", "''")[:250]
    ps = ("Add-Type -AssemblyName System.Windows.Forms; $n = New-Object System.Windows.Forms.NotifyIcon; "
          "$n.Icon = [System.Drawing.SystemIcons]::Information; $n.Visible = $true; "
          f"$n.ShowBalloonTip(10000, '{esc(title)}', '{esc(text)}', 'Info'); Start-Sleep 12; $n.Dispose()")
    try:
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                         creationflags=NO_WINDOW)
    except OSError:
        pass


def update():
    """Build, test, publish. Returns (ok, message for the owner)."""
    notes = []
    for name, args, timeout in STEPS:
        try:
            r = subprocess.run([str(PY), *args], cwd=HERE, capture_output=True, text=True, timeout=timeout,
                               creationflags=NO_WINDOW, encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return False, f"The {name} step took too long and was stopped. Save the file again to retry."
        out = (r.stdout + r.stderr).strip()
        log(f"{name} exit {r.returncode}\n{out}")
        notes += [l[6:] for l in out.splitlines() if l.startswith("NOTE: ")]
        if r.returncode:
            lines = [l for l in out.splitlines() if l.strip()]
            reason = next((l for l in lines if "products.csv problem" in l or "not in products.csv" in l),
                          "\n".join(lines[-6:]))
            return False, f"Not published: the {name} step failed.\n{reason}\nFix the file and save it again."
    return True, "\n".join([out.splitlines()[-1] if out else "published", *notes])


def main():
    lock = LOCK.open("w")
    try:
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        return                                           # already running
    log("watcher started")
    done = STATE.read_text().strip() if STATE.exists() else ""
    while True:
        try:
            fp = fingerprint()
            if fp != done:
                time.sleep(QUIET_SECONDS)
                if fingerprint() != fp:
                    continue                             # still being saved
                log("change seen; updating the site")
                ok, msg = update()
                stamp = f"{datetime.datetime.now():%d %b %Y %H:%M}"
                STATUS.write_text(f"{'OK' if ok else 'PROBLEM'}  {stamp}\n{msg}\n", encoding="utf-8")
                notify("Website updated" if ok else "Website NOT updated", msg if not ok else
                       "Your changes are live at eajayve1990.github.io/snsaarogya" + (" (see UPDATE-STATUS.txt)" if "\n" in msg else ""))
                done = fp
                STATE.write_text(fp)
        except OSError as e:                             # file open in Excel mid-save, disk hiccup: try again shortly
            log(f"waiting: {e}")
        except Exception as e:                           # never die silently in the background
            log(f"error: {e!r}")
        time.sleep(3)


if __name__ == "__main__":
    main()
