"""
python manage.py seed_demo          fill the empty database with demo data
python manage.py seed_demo --reset  delete ALL rows in the six tables first, then fill

Every demo account gets the password in SEED_PASSWORD (set it in .env). The two accounts
to demo with are buyer@example.edu and seller@example.edu. The data is the same on every
run (fixed random seed), and it is written in one transaction: all of it, or none.
"""

import os
import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.hashers import make_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from marketplace.models import Listing, Message, Order, Review, Textbook, User

USERS = [  # (first, last, email); the first two are the demo accounts
    ("Riley", "Chen", "buyer@example.edu"),
    ("Jordan", "Patel", "seller@example.edu"),
    ("Maya", "Rodriguez", None), ("Ethan", "Kim", None), ("Aisha", "Mohammed", None),
    ("Lucas", "Rossi", None), ("Sofia", "Nguyen", None), ("Daniel", "Okafor", None),
    ("Hannah", "Schmidt", None), ("Omar", "Haddad", None), ("Grace", "Liu", None),
    ("Marcus", "Johnson", None),
]

TEXTBOOKS = [  # (title, author, edition, subject, new price)
    ("Calculus: Early Transcendentals", "James Stewart", "8th", "Mathematics", 180),
    ("Thomas' Calculus", "George B. Thomas Jr.", "14th", "Mathematics", 165),
    ("Linear Algebra and Its Applications", "David C. Lay", "5th", "Mathematics", 140),
    ("Elementary Differential Equations", "William E. Boyce", "11th", "Mathematics", 150),
    ("Discrete Mathematics and Its Applications", "Kenneth H. Rosen", "8th", "Mathematics", 155),
    ("Introduction to Algorithms", "Thomas H. Cormen", "4th", "Computer Science", 120),
    ("Database System Concepts", "Abraham Silberschatz", "7th", "Computer Science", 130),
    ("Computer Systems: A Programmer's Perspective", "Randal E. Bryant", "3rd", "Computer Science", 140),
    ("Operating System Concepts", "Abraham Silberschatz", "10th", "Computer Science", 125),
    ("Python Crash Course", "Eric Matthes", "3rd", "Computer Science", 40),
    ("Artificial Intelligence: A Modern Approach", "Stuart Russell", "4th", "Computer Science", 160),
    ("Chemistry: The Central Science", "Theodore L. Brown", "14th", "Chemistry", 190),
    ("Organic Chemistry", "Paula Yurkanis Bruice", "8th", "Chemistry", 200),
    ("Organic Chemistry", "David Klein", "4th", "Chemistry", 185),
    ("Campbell Biology", "Lisa A. Urry", "12th", "Biology", 195),
    ("Molecular Biology of the Cell", "Bruce Alberts", "7th", "Biology", 150),
    ("Human Anatomy & Physiology", "Elaine N. Marieb", "11th", "Biology", 175),
    ("Fundamentals of Physics", "David Halliday", "11th", "Physics", 170),
    ("University Physics", "Hugh D. Young", "15th", "Physics", 180),
    ("Physics for Scientists and Engineers", "Raymond A. Serway", "10th", "Physics", 165),
    ("Principles of Economics", "N. Gregory Mankiw", "9th", "Economics", 150),
    ("Microeconomics", "Robert S. Pindyck", "9th", "Economics", 140),
    ("Macroeconomics", "Olivier Blanchard", "8th", "Economics", 135),
    ("Financial Accounting", "Jerry J. Weygandt", "12th", "Accounting", 160),
    ("Corporate Finance", "Stephen A. Ross", "13th", "Finance", 175),
    ("Essentials of Investments", "Zvi Bodie", "12th", "Finance", 150),
    ("Marketing Management", "Philip Kotler", "16th", "Marketing", 145),
    ("Statistics for Business and Economics", "David R. Anderson", "14th", "Statistics", 160),
    ("The Practice of Statistics", "Daren S. Starnes", "6th", "Statistics", 110),
    ("An Introduction to Statistical Learning", "Gareth James", "2nd", "Statistics", 70),
    ("Psychology", "David G. Myers", "13th", "Psychology", 120),
    ("Social Psychology", "David G. Myers", "13th", "Psychology", 115),
    ("They Say / I Say", "Gerald Graff", "5th", "Writing", 35),
    ("The Norton Anthology of English Literature", "Stephen Greenblatt", "10th", "English", 90),
    ("Give Me Liberty!", "Eric Foner", "6th", "History", 85),
    ("Sociology", "John J. Macionis", "17th", "Sociology", 110),
]

CONDITION_FACTOR = {"New": Decimal("0.85"), "Like new": Decimal("0.70"), "Good": Decimal("0.55"),
                    "Fair": Decimal("0.40"), "Poor": Decimal("0.25")}

NOTES = [
    "Some highlighting in the first few chapters, otherwise clean.",
    "No writing inside. Cover has a small crease.",
    "Used for one semester. Includes the unused online access code.",
    "Light pencil notes in the margins, easy to erase.",
    "Spine is a little worn but all pages are intact.",
    "Like new, barely opened. Smoke-free home.",
    "Can meet on campus near the student center.",
    "Loose-leaf version, comes in a binder.",
    "Required for the intro course this spring.",
    None, None, None,
]

CHATS = [  # alternating buyer, seller
    ["Hi! Is this still available?", "Yes, it is!", "Great, I'll put in a purchase request."],
    ["Does it come with the access code?", "No, sorry, just the book itself.", "That's fine, I only need the book."],
    ["Would you take a little less for it?", "I can take $5 off if you pick it up this week.", "Deal, thanks!"],
    ["Is this the edition used in the intro course?", "Yes, it's the one on the syllabus.",
     "Perfect.", "Let me know when you want to meet."],
    ["Hey, can we meet at the student center?", "Sure, how about Thursday at 2pm?", "Works for me, see you then."],
]

REVIEW_TEXT = {
    5: ["Book was exactly as described, quick and easy pickup.", "Super friendly seller, would buy again.",
        "Great condition and a fair price."],
    4: ["Good condition, a bit more highlighting than I expected.", "Smooth sale, slightly late to meet up."],
    3: ["Book was fine, communication was slow.", None],
    2: ["Condition was worse than the listing said."],
}


def isbn13(rng):
    digits = [9, 7, 8] + [rng.randint(0, 9) for _ in range(9)]
    check = (10 - sum(d * (1 if i % 2 == 0 else 3) for i, d in enumerate(digits)) % 10) % 10
    return "".join(map(str, digits + [check]))


class Command(BaseCommand):
    help = "Fill the database with demo users, textbooks, listings, orders, messages and reviews."

    def add_arguments(self, parser):
        parser.add_argument("--reset", action="store_true",
                            help="Delete every row in the six tables before seeding.")

    def handle(self, *args, **options):
        password = os.environ.get("SEED_PASSWORD")
        if not password:
            raise CommandError("Set SEED_PASSWORD in .env: it becomes every demo account's password.")
        if User.objects.exists() and not options["reset"]:
            raise CommandError("The database already has users. Use --reset to delete everything and reseed.")

        with transaction.atomic():
            if options["reset"]:
                for model in [Review, Order, Message, Listing, Textbook, User]:  # children before parents
                    model.objects.all().delete()
            self.seed(password)

        self.stdout.write(self.style.SUCCESS(
            f"Seeded {User.objects.count()} users, {Textbook.objects.count()} textbooks, "
            f"{Listing.objects.count()} listings, {Order.objects.count()} orders, "
            f"{Message.objects.count()} messages, {Review.objects.count()} reviews."))
        self.stdout.write("Demo logins (password = SEED_PASSWORD): buyer@example.edu, seller@example.edu")

    def seed(self, password):
        rng = random.Random(2026)
        now = timezone.now().replace(second=0, microsecond=0)
        hashed = make_password(password)  # hash once; every demo account shares it

        users = User.objects.bulk_create([
            User(first_name=f, last_name=l, email=e or f"{f}.{l}@example.edu".lower(), password=hashed)
            for f, l, e in USERS
        ])
        buyer, seller = users[0], users[1]

        textbooks = Textbook.objects.bulk_create([
            Textbook(title=t, author=a, edition=ed, subject=s, isbn=isbn13(rng)) for t, a, ed, s, _ in TEXTBOOKS
        ])
        new_price = {tb.pk: Decimal(row[4]) for tb, row in zip(textbooks, TEXTBOOKS)}

        # Listings: every textbook once, a third of them twice; the demo seller gets several.
        picks = textbooks + rng.sample(textbooks, 12)
        listings = []
        for i, textbook in enumerate(picks):
            condition = rng.choice(list(CONDITION_FACTOR))
            price = (new_price[textbook.pk] * CONDITION_FACTOR[condition]).quantize(Decimal("1")) - Decimal("0.01")
            listings.append(Listing(
                user=seller if i % 7 == 0 else rng.choice(users[2:] + [buyer]),
                textbook=textbook, price=max(price, Decimal("4.99")), condition=condition,
                description=rng.choice(NOTES), status=Listing.AVAILABLE,
                date_listed=now - timedelta(days=rng.randint(10, 80), minutes=rng.randint(0, 900)),
            ))
        listings = Listing.objects.bulk_create(listings)

        # Orders: 12 completed and 6 pending. The demo buyer has bought some; the demo seller has sold some.
        sellers_listings = [l for l in listings if l.user == seller]
        others = [l for l in listings if l.user not in (seller, buyer)]
        rng.shuffle(others)
        ordered = ([(l, buyer) for l in others[:4]]
                   + [(l, rng.choice(users[2:])) for l in sellers_listings[:3]]
                   + [(l, rng.choice([u for u in users[2:] if u != l.user])) for l in others[4:15]])
        statuses = ([Order.COMPLETED] * 3 + [Order.PENDING]          # demo buyer
                    + [Order.COMPLETED] * 2 + [Order.PENDING]        # demo seller
                    + [Order.COMPLETED] * 7 + [Order.PENDING] * 4)   # everyone else
        orders = []
        for (listing, who), status in zip(ordered, statuses):
            when = min(listing.date_listed + timedelta(days=rng.randint(1, 8), minutes=rng.randint(0, 600)),
                       now - timedelta(hours=2))
            orders.append(Order(buyer=who, listing=listing, total_price=listing.price, status=status,
                                purchase_date=when))
            listing.status = Listing.SOLD if status == Order.COMPLETED else Listing.PENDING
        orders = Order.objects.bulk_create(orders)
        Listing.objects.bulk_update([o.listing for o in orders], ["status"])

        # Messages: a short chat before every order, plus questions about books still for sale.
        chats = [(o.listing, o.buyer, o.purchase_date) for o in orders]
        for listing in [l for l in listings if l.status == Listing.AVAILABLE and l.user != buyer][:5]:
            chats.append((listing, buyer, now - timedelta(hours=rng.randint(3, 48))))
        for listing in [l for l in listings if l.user == seller and l.status == Listing.AVAILABLE][:2]:
            chats.append((listing, rng.choice(users[2:]), now - timedelta(hours=rng.randint(3, 48))))
        msgs = []
        for listing, asker, until in chats:
            lines = rng.choice(CHATS)
            # The day before `until`, starting between 9am and 3pm, one message every 1-2 hours.
            start = (until - timedelta(days=1)).replace(hour=rng.randint(9, 15), minute=rng.randint(0, 59))
            for n, text in enumerate(lines):
                from_buyer = n % 2 == 0
                msgs.append(Message(sender=asker if from_buyer else listing.user,
                                    receiver=listing.user if from_buyer else asker,
                                    listing=listing, message_text=text,
                                    time_sent=start + timedelta(hours=n * 2, minutes=rng.randint(0, 50))))
        Message.objects.bulk_create(msgs)

        # Reviews: most completed orders, but leave one of the demo buyer's unreviewed to demo the form.
        completed = [o for o in orders if o.status == Order.COMPLETED]
        reviewed = completed[1:-2]
        reviews = []
        for order in reviewed:
            rating = rng.choices([5, 4, 3, 2], weights=[50, 30, 15, 5])[0]
            reviews.append(Review(reviewer=order.buyer, reviewed_user=order.listing.user, order=order,
                                  rating=rating, review_text=rng.choice(REVIEW_TEXT[rating]),
                                  review_date=min(order.purchase_date + timedelta(days=rng.randint(1, 4)),
                                                  now - timedelta(hours=1))))
        Review.objects.bulk_create(reviews)
