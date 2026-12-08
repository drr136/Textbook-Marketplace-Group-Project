# Textbook-Marketplace-Group-Project

## Run it locally

Needs Python 3.12.

```bash
python3.12 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then paste the team's Neon connection string into DATABASE_URL
python manage.py runserver         # open http://127.0.0.1:8000
```

There is no `migrate` step. The tables are created by `database/schema.sql` (already run on Neon),
and the app's database role can read and write rows but cannot create or change tables.

Demo data: `python manage.py seed_demo --reset` deletes every row in the six tables and refills them
(12 users, 36 textbooks, 48 listings, 18 orders, messages and reviews). Demo logins are
`buyer@example.edu` and `seller@example.edu`, with the password set as `SEED_PASSWORD` in `.env`.

On Vercel, set `DATABASE_URL` and `SECRET_KEY` in Project → Settings → Environment Variables.
