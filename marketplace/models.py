"""
The six tables of database/schema.sql as Django models.

These classes do not create the tables; schema.sql did. They describe the tables to Django
so that views can read and write rows without hand-written SQL:

    class Meta:
        db_table = "listings"   # which table this class stands for
        managed = False         # the table exists; Django never creates, alters or drops it

Conventions:
  * Field names are the column names. A ForeignKey named `user` is the column user_id.
  * Primary keys are AutoField: the schema's INTEGER GENERATED ALWAYS AS IDENTITY.
    PostgreSQL picks the id; Django never sends one.
  * on_delete=PROTECT: the schema's REFERENCES have no ON DELETE clause, so PostgreSQL
    refuses to delete a row that others point to. PROTECT makes Django refuse first.
    The one exception is Message.listing (CASCADE): deleting a listing deletes its chat
    messages first, then the listing, inside one transaction.
  * The CHECK and UNIQUE constraints are in the database already. Repeating them here lets
    Django check them before the database has to, so a form can show a message.
"""

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class UserManager(BaseUserManager):
    def get_by_natural_key(self, email):
        # Log in with any capitalization of the email address.
        return self.get(email__iexact=email)

    def create_user(self, email, password, first_name, last_name):
        user = self.model(email=email.strip().lower(), first_name=first_name, last_name=last_name)
        user.set_password(password)  # stores a salted hash, never the password itself
        user.save()
        return user


class User(AbstractBaseUser):
    """A student who buys and sells. This table is also the login table (AUTH_USER_MODEL)."""

    user_id = models.AutoField(primary_key=True)
    first_name = models.CharField(max_length=50)
    last_name = models.CharField(max_length=50)
    email = models.EmailField(max_length=255, unique=True,
                              error_messages={"unique": "An account with this email already exists."})
    password = models.TextField(db_column="password_hash")  # a hash like pbkdf2_sha256$...
    last_login = None  # our users table has no last_login column

    objects = UserManager()

    USERNAME_FIELD = "email"
    EMAIL_FIELD = "email"
    REQUIRED_FIELDS = ["first_name", "last_name"]

    class Meta:
        db_table = "users"
        managed = False

    def __str__(self):
        return f"{self.first_name} {self.last_name}"


class Textbook(models.Model):
    """A book in the catalog. Many students can list copies of the same textbook."""

    textbook_id = models.AutoField(primary_key=True)
    title = models.CharField(max_length=255)
    author = models.CharField(max_length=150)
    isbn = models.CharField("ISBN", max_length=20, unique=True, null=True, blank=True,
                            error_messages={"unique": "A textbook with this ISBN is already in the catalog."})
    edition = models.CharField(max_length=50, null=True, blank=True)
    subject = models.CharField(max_length=100, null=True, blank=True)

    class Meta:
        db_table = "textbooks"
        managed = False
        ordering = ["title"]

    def __str__(self):
        edition = f", {self.edition} ed." if self.edition else ""
        return f"{self.title}{edition} ({self.author})"


class Listing(models.Model):
    """One copy of a textbook offered for sale by a student. The core record (full CRUD)."""

    CONDITIONS = [(c, c) for c in ["New", "Like new", "Good", "Fair", "Poor"]]
    AVAILABLE, PENDING, SOLD = "Available", "Pending", "Sold"
    STATUSES = [(AVAILABLE, AVAILABLE), (PENDING, PENDING), (SOLD, SOLD)]

    listing_id = models.AutoField(primary_key=True)
    user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="listings")  # the seller
    textbook = models.ForeignKey(Textbook, on_delete=models.PROTECT, related_name="listings")
    price = models.DecimalField(max_digits=10, decimal_places=2)
    condition = models.CharField(max_length=50, choices=CONDITIONS)
    description = models.TextField(null=True, blank=True)
    status = models.CharField(max_length=30, choices=STATUSES, default=AVAILABLE)
    date_listed = models.DateTimeField(default=timezone.now, null=True, editable=False)

    class Meta:
        db_table = "listings"
        managed = False
        ordering = ["-date_listed"]
        constraints = [
            models.CheckConstraint(condition=Q(price__gte=0), name="listings_price_check",
                                   violation_error_message="Price cannot be negative."),
        ]

    def __str__(self):
        return f"{self.textbook.title} (${self.price})"


class Order(models.Model):
    """A purchase request for a listing. UNIQUE(listing_id): a listing is sold at most once."""

    PENDING, COMPLETED, CANCELLED = "Pending", "Completed", "Cancelled"
    STATUSES = [(PENDING, PENDING), (COMPLETED, COMPLETED), (CANCELLED, CANCELLED)]

    order_id = models.AutoField(primary_key=True)
    buyer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="purchases")
    listing = models.OneToOneField(Listing, on_delete=models.PROTECT, related_name="order")
    purchase_date = models.DateTimeField(default=timezone.now, null=True, editable=False)
    total_price = models.DecimalField(max_digits=10, decimal_places=2)
    status = models.CharField(max_length=30, choices=STATUSES, default=PENDING)

    class Meta:
        db_table = "orders"
        managed = False
        ordering = ["-purchase_date"]
        constraints = [
            models.CheckConstraint(condition=Q(total_price__gte=0), name="orders_total_price_check",
                                   violation_error_message="The total price cannot be negative."),
        ]

    def __str__(self):
        return f"Order #{self.pk}"


class Message(models.Model):
    """A chat message between a buyer and a seller about one listing."""

    message_id = models.AutoField(primary_key=True)
    sender = models.ForeignKey(User, on_delete=models.PROTECT, related_name="sent_messages")
    receiver = models.ForeignKey(User, on_delete=models.PROTECT, related_name="received_messages")
    listing = models.ForeignKey(Listing, on_delete=models.CASCADE, related_name="chat_messages")
    message_text = models.TextField()
    time_sent = models.DateTimeField(default=timezone.now, null=True, editable=False)

    class Meta:
        db_table = "messages"
        managed = False
        ordering = ["time_sent", "message_id"]
        constraints = [
            models.CheckConstraint(condition=~Q(sender=F("receiver")), name="messages_check",
                                   violation_error_message="You cannot send a message to yourself."),
        ]

    def __str__(self):
        return f"{self.sender} -> {self.receiver}: {self.message_text[:30]}"


class Review(models.Model):
    """A buyer's rating of the seller after a completed order. UNIQUE(order_id): one per order."""

    RATINGS = [(5, "5 - Excellent"), (4, "4 - Good"), (3, "3 - Okay"), (2, "2 - Poor"), (1, "1 - Terrible")]

    review_id = models.AutoField(primary_key=True)
    reviewer = models.ForeignKey(User, on_delete=models.PROTECT, related_name="reviews_written")
    reviewed_user = models.ForeignKey(User, on_delete=models.PROTECT, related_name="reviews_received")
    order = models.OneToOneField(Order, on_delete=models.PROTECT, related_name="review",
                                 error_messages={"unique": "This order has already been reviewed."})
    rating = models.IntegerField(choices=RATINGS)
    review_text = models.TextField(null=True, blank=True)
    review_date = models.DateTimeField(default=timezone.now, null=True, editable=False)

    class Meta:
        db_table = "reviews"
        managed = False
        ordering = ["-review_date"]
        constraints = [
            models.CheckConstraint(condition=Q(rating__gte=1, rating__lte=5), name="reviews_rating_check",
                                   violation_error_message="Rating must be between 1 and 5."),
        ]

    def __str__(self):
        return f"{self.rating}/5 for {self.reviewed_user}"
