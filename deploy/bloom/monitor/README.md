# Мониторинг Bloom

Две маленькие программы на чистом Python, каждая запускается раз в минуту по cron.

| | Где | Что делает |
|---|---|---|
| `probe.py` | дроплет Bloom | контейнеры, бот, очередь уведомлений, ошибки 500, свежесть копии базы, диск, память. Пишет `status-<ключ>.json` в папку сайта |
| `watch.py` | другой сервер | открывает сайт, API, базу через API, проверяет сертификат, читает `status-<ключ>.json` и пишет в Telegram |

`watch.py` пишет после трёх неудач подряд (выкладка не вызывает тревогу), напоминает
каждые 3 часа и сообщает, когда всё починилось. Если замолчит сам `watch.py`,
через 15 минут об этом напишет `probe.py` от имени бота Bloom.

## Установка
Файл `/etc/bloom-monitor.env` на обоих серверах (`chmod 600`):

```
STATUS_KEY=   # openssl rand -hex 16, одинаковый на обоих
CHAT_ID=      # Telegram id, куда слать
# только на внешнем сервере:
BASE_URL=https://bloom.161-35-16-55.sslip.io
ALERT_BOT_TOKEN=   # другой бот, не Bloom: получатель должен был нажать у него Start
```

Программы лежат в `/opt/bloom-monitor/`. Cron, `/etc/cron.d/bloom-monitor`
(на внешнем сервере `watch.py` вместо `probe.py`):

```
* * * * * root flock -n /run/bloom-monitor.lock timeout 55 python3 /opt/bloom-monitor/probe.py 2>&1 | logger -t bloom-monitor
```

Проверка связи: `python3 /opt/bloom-monitor/watch.py --test`.
Что пошло не так у самого мониторинга: `journalctl -t bloom-monitor`.
Выключить на время работ: удалить `/etc/cron.d/bloom-monitor` на обоих серверах.
