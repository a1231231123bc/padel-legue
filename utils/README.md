# Dubai Courts Utils

Utilities for collecting real padel courts in Dubai, importing them to DB, and removing mock seed data.

## 1) Collect courts dataset

```bash
cd /Users/kurmachevpavel/myProjects/padel
python3 utils/dubai_padel_collect.py
```

Outputs:
- `utils/data/dubai_padel_courts.json`
- `utils/data/dubai_padel_courts.csv`

## 2) Import into DB

```bash
cd /Users/kurmachevpavel/myProjects/padel
DATABASE_URL='postgresql+asyncpg://user:pass@host:5432/db' \
python3 utils/dubai_padel_import.py --input utils/data/dubai_padel_courts.json --update-existing
```

## 3) Cleanup mock/seed data

```bash
cd /Users/kurmachevpavel/myProjects/padel
DATABASE_URL='postgresql+asyncpg://user:pass@host:5432/db' \
python3 utils/cleanup_mock_data.py --yes
```

This removes known seed records:
- users with telegram IDs from backend seed
- bookings with mock booking codes
- tournaments created by seed
- courts with names like `Корт ...`
