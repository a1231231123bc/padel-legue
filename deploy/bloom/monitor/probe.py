#!/usr/bin/env python3
"""Bloom monitor, inside part. Runs every minute on the droplet (cron, root).

Checks what cannot be seen from outside (containers, bot, notification queue,
backups, disk, memory) and writes the result into the static site as
status-<STATUS_KEY>.json, where watch.py on the other server reads it.
The file holds check names and short texts only: no secrets, no player data.

It sends a Telegram message itself in one case: watch.py has gone silent.
Read-only towards the app. Standard library only.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

APP = os.environ.get("BLOOM_DIR", "/opt/bloom-padel")
CONF = os.environ.get("MONITOR_CONF", "/etc/bloom-monitor.env")
STATE = os.environ.get("MONITOR_STATE", "/var/lib/bloom-monitor/probe.json")
WATCHER_ID = "bloom-monitor"  # X-Request-ID that watch.py sends
SERVICES = ("postgres", "redis", "backend", "bot")
WATCHER_SILENT_MIN = 15


def read_env(path):
    out = {}
    with open(path) as f:
        for line in f:
            m = re.match(r"\s*([A-Z_]+)=(.*)", line)
            if m:
                out[m[1]] = re.sub(r"\s+#.*$", "", m[2]).strip().strip("'\"")
    return out


def run(*cmd, timeout=20):
    p = subprocess.run(cmd, cwd=APP, timeout=timeout, text=True,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if p.returncode:
        raise RuntimeError("%s: exit %d" % (cmd[0], p.returncode))
    return p.stdout


def telegram(token, method, **params):
    """Call the Bot API. Errors carry no URL, because the URL holds the token."""
    url = "https://api.telegram.org/bot%s/%s" % (token, method)
    try:
        with urllib.request.urlopen(url, urllib.parse.urlencode(params).encode(), timeout=15) as r:
            return json.load(r)["result"]
    except Exception as e:
        raise RuntimeError("Telegram %s: %s" % (method, getattr(e, "code", type(e).__name__))) from None


def check_containers(state):
    bad = []
    restarts = {}
    for svc in SERVICES:
        cid = run("docker", "compose", "ps", "-a", "-q", svc).split()
        if not cid:
            bad.append("%s: нет контейнера" % svc)
            continue
        info = json.loads(run("docker", "inspect", cid[0]))[0]
        st = info["State"]
        health = (st.get("Health") or {}).get("Status", "healthy")
        if st["Status"] != "running" or health == "unhealthy":
            bad.append("%s: %s" % (svc, st["Status"] if st["Status"] != "running" else health))
        # Same container, higher counter: docker had to restart a crashed process.
        restarts[svc] = [info["Id"], info["RestartCount"], state.get("restarts", {}).get(svc, [0, 0, 0])[2]]
        old = state.get("restarts", {}).get(svc)
        if old and old[0] == info["Id"] and info["RestartCount"] > old[1]:
            restarts[svc][2] = time.time()
        if time.time() - restarts[svc][2] < 600:
            bad.append("%s: падал и перезапускался" % svc)
    state["restarts"] = restarts
    return "; ".join(bad)


def check_bot(token):
    # The bot polls, so updates waiting on Telegram's side mean nobody reads them.
    info = telegram(token, "getWebhookInfo")
    if info.get("url"):
        return "у бота включён webhook, опрос не работает"
    n = info.get("pending_update_count", 0)
    return "не забирает сообщения, ждут: %d" % n if n else ""


# A player who never pressed Start or blocked the bot: not a fault, and retrying
# will not help. The same answer for a group (negative chat id) is a fault.
UNREACHABLE_PLAYER = ("(coalesce(last_error, '') ~* 'chat not found|initiate conversation"
                      "|blocked by the user|user is deactivated'"
                      " and coalesce(payload->>'chat_id', '') not like '-%')")


def check_queue():
    sql = ("select count(*) filter (where status='pending' and attempts=0"
           " and scheduled_for < now() - interval '5 minutes'),"
           " count(*) filter (where status<>'sent' and attempts>0"
           " and created_at > now() - interval '30 minutes'"
           " and not " + UNREACHABLE_PLAYER + ") from outbox")
    stuck, failing = map(int, run("docker", "compose", "exec", "-T", "postgres", "psql",
                                  "-U", "bloom", "-d", "bloom", "-Atc", sql).strip().split("|"))
    if stuck:
        return "застряли уведомления: %d" % stuck
    return "уведомления не отправляются: %d за 30 минут" % failing if failing >= 3 else ""


def check_backup():
    folder = os.path.join(APP, "backups")
    dumps = [os.path.join(folder, f) for f in os.listdir(folder)
             if f.startswith("bloom-") and f.endswith(".dump")]
    if not dumps:
        return "нет ни одной копии базы"
    last = max(dumps, key=os.path.getmtime)
    age = (time.time() - os.path.getmtime(last)) / 3600
    if age > 26:
        return "последней копии базы %d ч" % age
    # A dump being written right now is still small, so give it a few minutes.
    if age > 0.1 and os.path.getsize(last) < 10_000:
        return "последняя копия базы пустая"
    return ""


def check_disk():
    d = shutil.disk_usage("/")
    pct = 100 * d.used / (d.used + d.free)
    return "диск занят на %d%%" % pct if pct >= 85 else ""


def check_memory():
    with open("/proc/meminfo") as f:
        mem = {k: int(v.split()[0]) // 1024 for k, v in (line.split(":") for line in f)}
    return "свободно памяти %d МБ" % mem["MemAvailable"] if mem["MemAvailable"] < 250 else ""


def http_log():
    """(status, request_id) of the backend's requests in the last minutes."""
    out = []
    since = "%dm" % WATCHER_SILENT_MIN
    for line in run("docker", "compose", "logs", "--no-log-prefix", "--since", since, "backend").splitlines():
        if '"http.request"' not in line:
            continue
        try:
            r = json.loads(line)
            out.append((r["status"], r.get("request_id"), r["timestamp"]))
        except (ValueError, KeyError):
            pass
    return out


def check_errors(log):
    edge = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - 300))
    n = sum(1 for status, _, ts in log if status >= 500 and ts > edge)
    return "ошибок 500 за 5 минут: %d" % n if n >= 3 else ""


def guard_watcher(log, state, checks, token, chat):
    """Tell the owner when the outside monitor stops asking, and when it is back."""
    now = time.time()
    if any(rid == WATCHER_ID for _, rid, _ in log):
        state["watcher_seen"] = now
        if state.pop("watcher_alerted", None):
            telegram(token, "sendMessage", chat_id=chat,
                     text="✅ Внешний мониторинг Bloom снова работает.")
        return
    seen = state.setdefault("watcher_seen", now)
    # A stopped backend has an empty log too; that one is watch.py's to report.
    if checks["containers"] or now - seen < WATCHER_SILENT_MIN * 60 or state.get("watcher_alerted"):
        return
    telegram(token, "sendMessage", chat_id=chat,
             text="⚠️ Внешний мониторинг Bloom молчит больше %d минут. Само приложение "
                  "работает, но о падении сейчас никто не сообщит." % WATCHER_SILENT_MIN)
    state["watcher_alerted"] = now


def main():
    conf = read_env(CONF)
    token = read_env(os.path.join(APP, ".env")).get("BOT_TOKEN", "")
    try:
        with open(STATE) as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}

    def safe(fn, *args):
        try:
            return fn(*args)
        except Exception as e:  # a check that cannot run is a failed check
            return "проверка не прошла (%s)" % (e if isinstance(e, RuntimeError) else type(e).__name__)

    log = []

    def errors():
        log.extend(http_log())
        return check_errors(log)

    checks = {
        "containers": safe(check_containers, state),
        "bot": safe(check_bot, token),
        "queue": safe(check_queue),
        "errors": safe(errors),
        "backup": safe(check_backup),
        "disk": safe(check_disk),
        "memory": safe(check_memory),
    }

    # deploy.sh swaps the whole folder, so for up to a minute there may be no file.
    target = os.path.join(APP, "frontend", "status-%s.json" % conf["STATUS_KEY"])
    try:
        with open(target + ".tmp", "w") as f:
            json.dump({"time": int(time.time()), "checks": checks}, f, ensure_ascii=False)
        os.chmod(target + ".tmp", 0o644)
        os.replace(target + ".tmp", target)
    except OSError as e:
        print("status file:", e, file=sys.stderr)

    try:
        guard_watcher(log, state, checks, token, conf["CHAT_ID"])
    except RuntimeError as e:
        print(e, file=sys.stderr)

    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".tmp", "w") as f:
        json.dump(state, f)
    os.replace(STATE + ".tmp", STATE)


if __name__ == "__main__":
    main()
