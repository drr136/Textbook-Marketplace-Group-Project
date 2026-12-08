# Textbook Marketplace

Students can sell used course books on campus and find a copy by title, author, ISBN, subject, or condition. Anyone can browse listings and the sales dashboard. A student who signs in can post a book, message a seller, request a purchase, and review a completed sale. The app records the agreed price and order status. Students arrange the exchange themselves.

## Run locally

Use Python 3.12 and the team's PostgreSQL database on Neon.

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

On Windows PowerShell, use `py -3.12 -m venv .venv`, `.\.venv\Scripts\Activate.ps1`, and `Copy-Item .env.example .env`.

1. Set `DATABASE_URL` in `.env` to the pooled connection string for the team's application role. Keep the TLS options supplied by Neon. For a persistent local login, also set `SECRET_KEY` to a private random value. Generate one locally with `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`.
2. Run `python manage.py check`, then `python manage.py runserver`. Open <http://127.0.0.1:8000/>.
3. The team database already has the six tables and demo data. The schema is managed with SQL. When preparing a **fresh, empty database**, apply `database/schema.sql` once with a role allowed to create tables. To populate that empty database, set a private `SEED_PASSWORD` and run `python manage.py seed_demo`. The seed creates 48 listings. Demo accounts include `buyer@example.edu` and `seller@example.edu`. Share their password privately for the class demo.

## Behind the product

The Django models map directly to the six tables in the ER diagram. The application role reads and writes rows. Schema changes belong to the database owner. [Database schema](database/schema.sql) · [ER diagram](database/er_diagram.png)

| Page or action | Database activity |
| --- | --- |
| Browse and listing details | Join available listings to textbooks and sellers. Details also load the seller's reviews. |
| Sell, edit, or delete a book | Insert, update, or delete a listing. The form rejects negative prices. Only the seller can change a listing, and a listing with an order is protected. |
| Accounts, messages, and reviews | Registration inserts a user with a hashed password. A message records both participants and its listing. A completed order can receive one buyer review. |
| Orders | Join orders, listings, textbooks, and users. Buyers see purchases and sellers see sales. The order stores the price agreed at reservation time. |
| Dashboard | Group listings by textbook subject and compute counts and completed-sale revenue. Pending reservations contribute to the pending count. |

**What the purchase transaction protects.** When a buyer submits a request, Django opens a PostgreSQL transaction and locks the listing row. After checking availability and ownership, it inserts a pending order and marks the listing pending. Both writes commit together. A second buyer waits for the lock and then sees the updated status. Seller confirmation updates the order to Completed and the listing to Sold together. Cancelling a pending request removes that order and reopens the listing in one transaction, which frees the unique order slot for another buyer. [Order views](marketplace/order_views.py)

## Additional features

- **Search and filters.** Students can combine title, author, or ISBN search with subject and condition filters on Browse.
- **Download my order history.** Open **Orders → Download order history (CSV)**. Each row shows whether the student bought or sold the book, its title, the order date in New York time, the agreed price in dollars, and its status. The export uses the signed-in student's account to select rows. A new account gets a file with column headings.

## Deployment on Vercel and Neon

1. In the repository owner's Vercel account, import `drr136/Textbook-Marketplace-Group-Project` or open its existing project. Use the repository root, the Django framework preset, and the branch containing the team's reviewed code. The preset discovers `manage.py`, reads `django_project.wsgi.application`, and collects the static files.
2. In **Settings → Environment Variables**, set `DATABASE_URL` to the team's pooled Neon application-role URL and `SECRET_KEY` to a stable, privately generated Django key. Set the variables for Production and any Preview environment being tested. A Neon test branch can supply the Preview URL within the same project. Keep demo seed credentials out of the deployment.
3. Enable Vercel's system environment variables. Django accepts the deployment, branch, and production hostnames Vercel supplies. For another project domain, add its exact hostname to `DJANGO_ALLOWED_HOSTS` (comma-separated). Public deployments disable debug mode, require a TLS database connection, and send login and CSRF cookies over HTTPS.
4. Deploy after setting the variables. Open the Production domain in a signed-out private window on a laptop and a phone. Check Browse and Dashboard, then sign in with the demo accounts and exercise the order flow and CSV download. Submit the verified Production URL on Canvas with the demo credentials. Tag the integrated commit `final` once it is the revision the team will demo.

## Testing

The test suite uses Django's temporary PostgreSQL test database. Point the test command at a local PostgreSQL instance with permission to create a test database. It installs the team's SQL schema in the temporary database. For example, with a local PostgreSQL role matching your operating system account:

```sh
DATABASE_URL=postgresql://localhost/postgres python manage.py test marketplace
```

The 12 automated tests cover public pages, listing CRUD and validation, combined search filters, registration and login, messaging, owner permissions, CSRF, reservations and rollback, cancellation and rebooking, reviews, dashboard totals, CSV privacy, and Vercel settings. To reproduce the transaction rollback test, run `python manage.py test marketplace.tests.MarketplaceTests.test_purchase_is_rolled_back_if_listing_update_fails` with the same local database setting. [Test suite](marketplace/tests.py)

## Team contributions

**Dan** designed the six related tables, their keys and constraints, and the ER diagram. The schema defines the relationships the Django models use.

**Jerome** mapped the SQL tables to Django models and built the account, listing, messaging, and review flows. He added form validation, the Neon connection setup, and realistic demo data.

**Bobby** built the Bootstrap templates, navigation, forms, and responsive page layouts that students use to browse and manage listings.

**Veronica** developed the purchase and sale operations, search filters, and sales dashboard, including the subject-level aggregation and recent completed sales.

**Truphena** configured the Django deployment for Vercel and Neon, added the personal order-history CSV export, wrote the PostgreSQL tests and README, and fixed integration errors found while exercising the public pages and order flow.

## How AI was used

We used AI to brainstorm six database constraints, double-check the SQL schema against the Django models, and edit this README. ChatGPT helped configure and review the app’s Vercel and Neon settings. It also helped implement the order-history CSV export, fix checkout and dashboard errors, and write and run the PostgreSQL tests.
