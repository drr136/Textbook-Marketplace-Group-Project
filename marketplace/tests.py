import csv
import io
import runpy
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.core.management.utils import get_random_secret_key
from django.db import connection
from django.test import Client, SimpleTestCase, TestCase
from django.urls import reverse

from .models import Listing, Message, Order, Review, Textbook, User


class MarketplaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        # These are unmanaged tables. Install the team's SQL in Django's temporary test DB.
        if connection.vendor != "postgresql":
            raise RuntimeError("Run these tests with DATABASE_URL pointing to a local PostgreSQL server.")
        with connection.cursor() as cursor:
            cursor.execute((Path(settings.BASE_DIR) / "database/schema.sql").read_text())
        cls.seller = User.objects.create(email="seller@example.test", first_name="Sam", last_name="Seller")
        cls.buyer = User.objects.create(email="buyer@example.test", first_name="Kai", last_name="Buyer")
        cls.other = User.objects.create(email="other@example.test", first_name="Lee", last_name="Student")
        cls.book = Textbook.objects.create(title="Statistics, Volume 1", author="A. Reader",
                                          subject="Mathematics", isbn="9780123456786")
        cls.listing = Listing.objects.create(user=cls.seller, textbook=cls.book,
                                             condition="Good", price=Decimal("24.50"))

    def path(self, name, *args):
        return reverse(name, args=args)

    def reserve(self):
        self.client.force_login(self.buyer)
        response = self.client.post(self.path("order_create", self.listing.pk))
        order = Order.objects.get(listing=self.listing)
        self.assertRedirects(response, self.path("order_detail", order.pk))
        return order

    def test_public_pages_and_combined_filters(self):
        other = Textbook.objects.create(title="Studio Art", author="B. Painter", subject="Fine Arts")
        Listing.objects.create(user=self.other, textbook=other, condition="New", price=15)
        Listing.objects.create(user=self.other, textbook=self.book, condition="Good", price=9, status=Listing.SOLD)
        result = self.client.get(self.path("listing_list"), {"q": "reader", "subject": "mathematics", "condition": "Good"})
        self.assertContains(result, self.book.title)
        self.assertQuerySetEqual(result.context["listings"], [self.listing])
        self.assertContains(result, 'value="Good" selected')
        self.assertNotContains(result, other.title)
        for name, args in [("listing_detail", [self.listing.pk]), ("profile", [self.seller.pk]),
                           ("dashboard", []), ("login", []), ("register", [])]:
            with self.subTest(page=name):
                self.assertEqual(self.client.get(self.path(name, *args)).status_code, 200)

    def test_listing_crud_and_invalid_price(self):
        self.client.force_login(self.seller)
        data = {"textbook": self.book.pk, "condition": "Fair", "description": "Pencil notes", "price": "-1"}
        create = self.path("listing_create")
        self.assertContains(self.client.post(create, data), "Price cannot be negative")
        self.assertEqual(Listing.objects.count(), 1)
        data["price"] = "10.00"
        result = self.client.post(create, data)
        copy = Listing.objects.get(description="Pencil notes")
        self.assertRedirects(result, self.path("listing_detail", copy.pk))
        data.update(price="8.00", status=Listing.AVAILABLE)
        self.client.post(self.path("listing_update", copy.pk), data)
        copy.refresh_from_db()
        self.assertEqual(copy.price, Decimal("8.00"))
        self.client.post(self.path("listing_delete", copy.pk))
        self.assertFalse(Listing.objects.filter(pk=copy.pk).exists())

    def test_purchase_and_confirmation_update_both_tables(self):
        self.client.force_login(self.buyer)
        self.assertContains(self.client.get(self.path("order_create", self.listing.pk)), self.book.title)
        order = self.reserve()
        self.listing.refresh_from_db()
        self.assertEqual((order.total_price, order.status, self.listing.status),
                         (self.listing.price, Order.PENDING, Listing.PENDING))
        self.client.force_login(self.other)
        self.client.post(self.path("order_create", self.listing.pk))
        self.assertEqual(Order.objects.count(), 1)
        self.client.post(self.path("confirm_order", order.pk))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.PENDING)
        self.client.force_login(self.seller)
        self.assertEqual(self.client.get(self.path("confirm_order", order.pk)).status_code, 405)
        self.client.post(self.path("confirm_order", order.pk))
        self.client.post(self.path("confirm_order", order.pk))
        order.refresh_from_db()
        self.listing.refresh_from_db()
        self.assertEqual((order.status, self.listing.status), (Order.COMPLETED, Listing.SOLD))
        dashboard = self.client.get(self.path("dashboard"))
        self.assertEqual(dashboard.context["total_revenue"], order.total_price)
        self.assertEqual(list(dashboard.context["subject_summary"])[0]["completed_sales"], 1)
        self.assertContains(dashboard, self.book.title)

    def test_purchase_is_rolled_back_if_listing_update_fails(self):
        self.client.force_login(self.buyer)
        with patch.object(Listing, "save", side_effect=RuntimeError("interrupted update")):
            with self.assertRaisesMessage(RuntimeError, "interrupted update"):
                self.client.post(self.path("order_create", self.listing.pk))
        self.listing.refresh_from_db()
        self.assertFalse(Order.objects.filter(listing=self.listing).exists())
        self.assertEqual(self.listing.status, Listing.AVAILABLE)

    def test_cancelling_pending_request_allows_another_buyer(self):
        order = self.reserve()
        self.client.force_login(self.other)
        self.client.post(self.path("cancel_order", order.pk))
        self.assertTrue(Order.objects.filter(pk=order.pk).exists())
        self.client.force_login(self.buyer)
        self.client.post(self.path("cancel_order", order.pk))
        self.listing.refresh_from_db()
        self.assertEqual(self.listing.status, Listing.AVAILABLE)
        self.assertFalse(Order.objects.filter(listing=self.listing).exists())
        self.client.force_login(self.other)
        self.client.post(self.path("order_create", self.listing.pk))
        self.assertEqual(Order.objects.get(listing=self.listing).buyer, self.other)

    def test_owner_permissions_and_csrf(self):
        self.client.force_login(self.seller)
        self.client.post(self.path("order_create", self.listing.pk))
        self.assertFalse(Order.objects.exists())
        self.client.force_login(self.other)
        self.client.post(self.path("listing_delete", self.listing.pk))
        self.assertTrue(Listing.objects.filter(pk=self.listing.pk).exists())
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.buyer)
        self.assertEqual(browser.post(self.path("order_create", self.listing.pk)).status_code, 403)
        self.assertFalse(Order.objects.exists())

    def test_registration_login_and_messaging(self):
        password = get_random_secret_key()
        email = "new.student@example.test"
        form = {"first_name": "New", "last_name": "Student", "email": email,
                "password1": password, "password2": password}
        self.assertRedirects(self.client.post(self.path("register"), form), self.path("listing_list"))
        self.client.post(self.path("logout"))
        self.assertRedirects(self.client.post(self.path("login"), {"username": email, "password": password}),
                             self.path("listing_list"))
        thread = self.path("message_thread", self.listing.pk, self.seller.pk)
        self.assertRedirects(self.client.post(thread, {"message_text": "Is the workbook included?"}), thread)
        self.assertEqual(Message.objects.get().receiver, self.seller)
        self.client.force_login(self.seller)
        self.assertContains(self.client.get(self.path("inbox")), "Is the workbook included?")

    def test_completed_order_accepts_one_buyer_review(self):
        order = self.reserve()
        self.client.force_login(self.seller)
        self.client.post(self.path("confirm_order", order.pk))
        self.client.force_login(self.buyer)
        url = self.path("review_create", order.pk)
        self.client.post(url, {"rating": 5, "review_text": "Accurate description."})
        self.client.post(url, {"rating": 1, "review_text": "Duplicate"})
        self.assertEqual(Review.objects.filter(order=order).count(), 1)
        self.assertContains(self.client.get(self.path("profile", self.seller.pk)), "Accurate description.")

    def test_csv_contains_only_my_purchases_and_sales(self):
        purchase = self.reserve()
        title = '=Study Notes, "Revised"'
        other_book = Textbook.objects.create(title=title, author="Student")
        sold_listing = Listing.objects.create(user=self.buyer, textbook=other_book, condition="Good", price=5)
        sale = Order.objects.create(listing=sold_listing, buyer=self.other, total_price=5, status=Order.COMPLETED)
        unrelated = Listing.objects.create(user=self.seller, textbook=self.book, condition="Good", price=3)
        Order.objects.create(listing=unrelated, buyer=self.other, total_price=3)
        page = self.client.get(self.path("order_list"))
        self.assertContains(page, self.path("order_export"))
        response = self.client.get(self.path("order_export"))
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response["Content-Disposition"])
        self.assertIn("no-store", response["Cache-Control"])
        rows = {row["Order"]: row for row in csv.DictReader(io.StringIO(response.content.decode()))}
        self.assertEqual(set(rows), {str(purchase.pk), str(sale.pk)})
        self.assertEqual(rows[str(purchase.pk)]["Activity"], "Purchase")
        self.assertEqual(rows[str(purchase.pk)]["Total (USD)"], "24.50")
        self.assertEqual(rows[str(sale.pk)]["Activity"], "Sale")
        self.assertEqual(rows[str(sale.pk)]["Textbook"], "'" + title)

    def test_empty_history_and_anonymous_export(self):
        url = self.path("order_export")
        self.assertRedirects(self.client.get(url), self.path("login") + "?next=" + url)
        self.client.force_login(self.other)
        rows = list(csv.reader(io.StringIO(self.client.get(url).content.decode())))
        self.assertEqual(len(rows), 1)
        self.assertIn("Total (USD)", rows[0])


class DeploymentSettingsTests(SimpleTestCase):
    def load_settings(self, **overrides):
        environment = {
            "VERCEL": "1",
            "SECRET_KEY": get_random_secret_key(),
            "DATABASE_URL": "postgresql://localhost/textbook_test",
            "VERCEL_URL": "preview.example.test",
            "VERCEL_BRANCH_URL": "branch.example.test",
            "VERCEL_PROJECT_PRODUCTION_URL": "market.example.test",
            "DJANGO_ALLOWED_HOSTS": "",
            "PYTHON_DOTENV_DISABLED": "1",
            **overrides,
        }
        with patch.dict("os.environ", environment):
            return runpy.run_path(str(Path(settings.BASE_DIR) / "django_project/settings.py"))

    def test_vercel_hosts_cookies_and_database(self):
        public = self.load_settings()
        self.assertFalse(public["DEBUG"])
        self.assertTrue(public["CSRF_COOKIE_SECURE"] and public["SESSION_COOKIE_SECURE"])
        self.assertEqual(set(public["ALLOWED_HOSTS"]),
                         {"market.example.test", "branch.example.test", "preview.example.test"})
        self.assertEqual(public["DATABASES"]["default"]["OPTIONS"]["sslmode"], "require")

    def test_missing_or_unsuitable_production_configuration(self):
        for override in [{"SECRET_KEY": ""}, {"DATABASE_URL": ""}, {"DATABASE_URL": "sqlite:///:memory:"},
                         {"DATABASE_URL": "postgresql://localhost/textbook_test?sslmode=disable"}]:
            with self.subTest(override=list(override)), self.assertRaises(ImproperlyConfigured):
                self.load_settings(**override)
