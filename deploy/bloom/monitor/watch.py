#!/usr/bin/env python3
"""Bloom monitor, outside part. Runs every minute on ANOTHER server (cron).

Opens Bloom the way a player does (site, API, database behind the API,
certificate), reads the inside checks published by probe.py, and messages
the owner in Telegram when something breaks and when it is fixed.
Standard library only.

watch.py          one round
watch.py --test   one round, then send its result to Telegram
"""

import json
import os
import re
import shutil
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

CONF = os.environ.get("MONITOR_CONF", "/etc/bloom-monitor.env")
STATE = os.environ.get("MONITOR_STATE", "/var/lib/bloom-monitor/watch.json")
FAILS_TO_ALERT = 3        # rounds in a row, so a deploy restart stays quiet
OKS_TO_RECOVER = 2
REMIND_SEC = 3 * 3600
STALE_SEC = 300           # inside checks older than this mean probe.py is dead
CERT_DAYS = 10            # Caddy renews 30 days ahead

NAMES = {
    "site": "Приложение не открывается",
    "api": "Сервер не отвечает",
    "db": "База не отвечает",
    "cert": "Сертификат",
    "own_disk": "Диск сервера мониторинга",
    "probe": "Внутренние проверки",
    "containers": "Контейнеры",
    "bot": "Бот",
    "queue": "Очередь уведомлений",
    "errors": "Ошибки сервера",
    "backup": "Резервная копия",
    "disk": "Диск",
    "memory": "Память",
}


def read_env(path):
    with open(path) as f:
        return dict(re.findall(r"^([A-Z_]+)=['\"]?([^'\"\s#]*)", f.read(), re.M))


def fetch(url):
    """(status, body); raises RuntimeError with a short reason when unreachable."""
    req = urllib.request.Request(url, headers={"X-Request-ID": "bloom-monitor",
                                               "User-Agent": "bloom-monitor"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read(200_000).decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000).decode("utf-8", "replace")
    except (OSError, ValueError) as e:
        reason = getattr(e, "reason", e)
        raise RuntimeError("нет ответа за 10 секунд" if isinstance(reason, socket.timeout)
                           else "нет соединения (%s)" % type(reason).__name__) from None


def check_site(base):
    code, body = fetch(base + "/")
    return "" if code == 200 and 'id="root"' in body else "код %d" % code


def check_api(base):
    code, body = fetch(base + "/health")
    return "" if code == 200 and '"ok"' in body else "код %d" % code


def check_db(base):
    # A public address that looks a row up by key. No such row: 404 from the app.
    code, body = fetch(base + "/api/v1/announcement-images/monitor.jpg")
    return "" if code == 404 and "Image not found" in body else "код %d" % code


def check_cert(base):
    host = urllib.parse.urlsplit(base).hostname
    try:
        with socket.create_connection((host, 443), timeout=10) as raw:
            with ssl.create_default_context().wrap_socket(raw, server_hostname=host) as s:
                end = ssl.cert_time_to_seconds(s.getpeercert()["notAfter"])
    except ssl.SSLError:
        return "не проходит проверку"
    except OSError:
        return ""  # unreachable: the site check reports it
    days = (end - time.time()) / 86400
    return "истекает через %d дн." % days if days < CERT_DAYS else ""


def check_own_disk(_base):
    # A full disk here would silence the monitor itself.
    d = shutil.disk_usage("/")
    pct = 100 * d.used / (d.used + d.free)
    return "занят на %d%%" % pct if pct >= 90 else ""


def read_probe(base, key):
    """Inside checks, plus "probe" itself: is that report there and fresh."""
    try:
        code, body = fetch(base + "/status-%s.json" % key)
        data = json.loads(body) if code == 200 else {}
        age = time.time() - data["time"]
    except (RuntimeError, ValueError, KeyError, TypeError):
        return {"probe": "нет данных с сервера"}
    if age > STALE_SEC:
        return {"probe": "не обновлялись %d мин" % (age / 60)}
    return {"probe": "", **data["checks"]}


def collect(conf):
    base = conf["BASE_URL"].rstrip("/")
    checks = {}
    for name, fn in (("site", check_site), ("api", check_api), ("db", check_db), ("cert", check_cert),
                     ("own_disk", check_own_disk)):
        try:
            checks[name] = fn(base)
        except RuntimeError as e:
            checks[name] = str(e)
    if checks["api"]:
        checks.pop("db")  # says the same thing twice
    checks.update(read_probe(base, conf["STATUS_KEY"]))
    if checks["site"] and checks["api"]:
        checks.pop("probe")  # the whole server is unreachable
    return checks


def duration(sec):
    m = max(1, round(sec / 60))
    return "%d мин" % m if m < 60 else "%d ч %d мин" % divmod(m, 60)


def step(state, checks, now):
    """Update per-check counters. Returns (broken, reminded, fixed) lines."""
    broken, reminded, fixed = [], [], []
    for name, err in checks.items():
        s = state.setdefault(name, {"fails": 0, "oks": 0})
        title = NAMES.get(name, name)
        if err:
            if not s["fails"]:
                s["since"] = s.get("since") if s.get("alerted") else now
            s["fails"] += 1
            s["oks"] = 0
            line = "%s: %s" % (title, err)
            if not s.get("alerted") and s["fails"] >= FAILS_TO_ALERT:
                s["alerted"] = now
                broken.append(line)
            elif s.get("alerted") and now - s["alerted"] >= REMIND_SEC:
                s["alerted"] = now
                reminded.append("%s, уже %s" % (line, duration(now - s["since"])))
        else:
            s["fails"] = 0
            s["oks"] += 1
            if s.get("alerted") and s["oks"] >= OKS_TO_RECOVER:
                fixed.append("%s, длилось %s" % (title, duration(now - s["since"])))
                del s["alerted"]
    return broken, reminded, fixed


def message(broken, reminded, fixed):
    parts = []
    for head, lines in (("🔴 Bloom: проблема", broken), ("🟠 Bloom: всё ещё не работает", reminded),
                        ("✅ Bloom: снова в порядке", fixed)):
        if lines:
            parts.append("\n".join([head] + ["• " + x for x in lines]))
    return "\n\n".join(parts)


def send(conf, text):
    data = urllib.parse.urlencode({"chat_id": conf["CHAT_ID"], "text": text}).encode()
    try:
        urllib.request.urlopen("https://api.telegram.org/bot%s/sendMessage" % conf["ALERT_BOT_TOKEN"],
                               data, timeout=15).close()
    except Exception as e:  # never print the URL: it holds the token
        raise SystemExit("Telegram: %s" % getattr(e, "code", type(e).__name__)) from None


def main():
    conf = read_env(CONF)
    checks = collect(conf)
    if "--test" in sys.argv:
        bad = ["• %s: %s" % (NAMES.get(k, k), v) for k, v in checks.items() if v]
        send(conf, "🔔 Bloom: проверка мониторинга\n" +
             ("\n".join(bad) if bad else "Всё в порядке, проверок: %d." % len(checks)))
        print(json.dumps(checks, ensure_ascii=False, indent=1))
        return
    try:
        with open(STATE) as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    text = message(*step(state, checks, time.time()))
    if text:
        send(conf, text)  # exits on failure with the state unsaved: tried again next minute
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    with open(STATE + ".tmp", "w") as f:
        json.dump(state, f)
    os.replace(STATE + ".tmp", STATE)


if __name__ == "__main__":
    main()
