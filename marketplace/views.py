"""
Views: accounts, listings (full CRUD, the core record), textbooks, messages and reviews.

Every view follows the same pattern:
  GET  -> read rows through the models and render a template,
  POST -> validate a form; if valid, write to the database and redirect (so a refresh
          never submits twice); if not, show the same page again with the error messages.

Order views are in order_views.py.
"""

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Avg, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import ListingForm, ListingUpdateForm, MessageForm, RegisterForm, ReviewForm, TextbookForm
from .models import Listing, Message, Order, Review, User


def _reviews_of(seller):
    """Reviews a seller received (reviews JOIN users for the reviewer's name) and their average."""
    reviews = seller.reviews_received.select_related("reviewer")
    return list(reviews), reviews.aggregate(avg=Avg("rating"))["avg"]


# ---------------------------------------------------------------- accounts

def register(request):
    if request.user.is_authenticated:
        return redirect("listing_list")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()  # INSERT INTO users
        login(request, user)
        messages.success(request, f"Welcome, {user.first_name}! Your account is ready.")
        return redirect("listing_list")
    return render(request, "accounts/register.html", {"form": form})


def profile(request, pk):
    profile_user = get_object_or_404(User, pk=pk)
    reviews, average_rating = _reviews_of(profile_user)
    return render(request, "accounts/profile.html", {
        "profile_user": profile_user,
        "listings": profile_user.listings.select_related("textbook"),
        "reviews": reviews,
        "average_rating": average_rating,
    })


# ---------------------------------------------------------------- listings (CRUD)

def listing_list(request):
    """Browse: every available listing with its textbook and seller (listings JOIN textbooks JOIN users)."""
    listings = Listing.objects.filter(status=Listing.AVAILABLE).select_related("textbook", "user")
    return render(request, "listings/list.html", {"listings": listings})


def listing_detail(request, pk):
    listing = get_object_or_404(Listing.objects.select_related("textbook", "user"), pk=pk)
    seller_reviews, average_rating = _reviews_of(listing.user)
    return render(request, "listings/detail.html", {
        "listing": listing,
        "seller_reviews": seller_reviews,
        "average_rating": average_rating,
    })


@login_required
def listing_create(request):
    form = ListingForm(request.POST or None, initial={"textbook": request.GET.get("textbook")})
    if request.method == "POST" and form.is_valid():
        listing = form.save(commit=False)
        listing.user = request.user  # the seller is whoever is logged in, never a form field
        listing.status = Listing.AVAILABLE
        listing.save()  # INSERT INTO listings
        messages.success(request, "Your listing is live.")
        return redirect("listing_detail", pk=listing.pk)
    return render(request, "listings/form.html", {"form": form})


def _refuse_change(request, listing):
    """Business rules for editing or deleting a listing. Returns a redirect if the change is not allowed."""
    if listing.user_id != request.user.pk:
        messages.error(request, "You can only change your own listings.")
        return redirect("listing_detail", pk=listing.pk)
    if Order.objects.filter(listing=listing).exists():
        messages.error(request, "This listing already has an order, so it can no longer be edited or deleted.")
        return redirect("listing_detail", pk=listing.pk)
    return None


@login_required
def listing_update(request, pk):
    listing = get_object_or_404(Listing.objects.select_related("textbook"), pk=pk)
    refused = _refuse_change(request, listing)
    if refused:
        return refused
    form = ListingUpdateForm(request.POST or None, instance=listing)
    if request.method == "POST" and form.is_valid():
        form.save()  # UPDATE listings SET ... WHERE listing_id = pk
        messages.success(request, "Your listing was updated.")
        return redirect("listing_detail", pk=listing.pk)
    return render(request, "listings/form.html", {"form": form, "listing": listing})


@login_required
def listing_delete(request, pk):
    listing = get_object_or_404(Listing.objects.select_related("textbook"), pk=pk)
    refused = _refuse_change(request, listing)
    if refused:
        return refused
    if request.method == "POST":
        # Deletes the listing's chat messages first (on_delete=CASCADE), then the listing itself.
        listing.delete()
        messages.success(request, f"Your listing for {listing.textbook.title} was deleted.")
        return redirect("profile", pk=request.user.pk)
    return render(request, "listings/confirm_delete.html", {"listing": listing})


# ---------------------------------------------------------------- textbooks

@login_required
def textbook_create(request):
    form = TextbookForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        textbook = form.save()  # INSERT INTO textbooks
        messages.success(request, f"Added {textbook.title}. Now set your price and condition.")
        return redirect(f"{reverse('listing_create')}?textbook={textbook.pk}")
    return render(request, "textbooks/form.html", {"form": form})


# ---------------------------------------------------------------- messages

@login_required
def inbox(request):
    """One row per conversation (a listing + the other student), showing the latest message."""
    me = request.user
    latest_first = (Message.objects.filter(Q(sender=me) | Q(receiver=me))
                    .select_related("sender", "receiver", "listing__textbook")
                    .order_by("-time_sent", "-message_id"))
    conversations, seen = [], set()
    for msg in latest_first:
        other_user = msg.receiver if msg.sender_id == me.pk else msg.sender
        key = (msg.listing_id, other_user.pk)
        if key not in seen:
            seen.add(key)
            conversations.append({"listing": msg.listing, "other_user": other_user, "last_message": msg})
    return render(request, "messages/inbox.html", {"conversations": conversations})


@login_required
def message_thread(request, listing_pk, user_pk):
    listing = get_object_or_404(Listing.objects.select_related("textbook", "user"), pk=listing_pk)
    other_user = get_object_or_404(User, pk=user_pk)
    me = request.user
    if other_user == me:
        messages.info(request, "This is your own listing. Messages from buyers show up in your inbox.")
        return redirect("listing_detail", pk=listing.pk)
    if listing.user_id not in (me.pk, other_user.pk):
        # A conversation about a listing is always between its seller and one other student.
        messages.error(request, "You can only message the seller of this listing.")
        return redirect("listing_detail", pk=listing.pk)

    form = MessageForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            Message.objects.create(sender=me, receiver=other_user, listing=listing,
                                   message_text=form.cleaned_data["message_text"])  # INSERT INTO messages
            return redirect("message_thread", listing_pk=listing.pk, user_pk=other_user.pk)
        for error in form.errors.get("message_text", []):
            messages.error(request, error)

    chat_messages = (Message.objects.filter(listing=listing)
                     .filter(Q(sender=me, receiver=other_user) | Q(sender=other_user, receiver=me))
                     .select_related("sender"))
    return render(request, "messages/thread.html", {
        "chat_messages": chat_messages, "listing": listing, "other_user": other_user, "form": form,
    })


# ---------------------------------------------------------------- reviews

@login_required
def review_create(request, order_pk):
    order = get_object_or_404(Order.objects.select_related("buyer", "listing__textbook", "listing__user"),
                              pk=order_pk)
    if order.buyer_id != request.user.pk:
        messages.error(request, "Only the buyer can review this order.")
        return redirect("order_list")
    if order.status != Order.COMPLETED:
        messages.error(request, "You can review the seller once the sale is completed.")
        return redirect("order_detail", pk=order.pk)
    if Review.objects.filter(order=order).exists():
        messages.info(request, "You have already reviewed this order.")
        return redirect("order_detail", pk=order.pk)

    form = ReviewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        review = form.save(commit=False)
        review.reviewer = request.user
        review.reviewed_user = order.listing.user  # the seller
        review.order = order
        try:
            with transaction.atomic():
                review.save()  # INSERT INTO reviews
        except IntegrityError:
            # UNIQUE (order_id) in the database: a second review of the same order (e.g. a double click).
            messages.info(request, "You have already reviewed this order.")
            return redirect("order_detail", pk=order.pk)
        messages.success(request, f"Thanks! Your review of {order.listing.user.first_name} is posted.")
        return redirect("order_detail", pk=order.pk)
    return render(request, "reviews/form.html", {"form": form, "order": order})


# ---------------------------------------------------------------- dashboard
def dashboard(request):
    total_listings = Listing.objects.count()
    available_listings = Listing.objects.filter(status="Available").count()
    pending_orders = Order.objects.filter(status="Pending").count()

    completed_orders_qs = Order.objects.filter(status="Completed")
    completed_sales_count = completed_orders_qs.count()
    total_revenue = completed_orders_qs.aggregate(
        total=Coalesce(Sum("total_price"), Decimal("0.00"))
    )["total"]
    subject_summary = (
        Listing.objects.values("textbook__subject")
        .annotate(
            total_listings=Count("id", distinct=True),
            available_listings=Count(
                "id",
                filter=Q(status="Available"),
                distinct=True,
            ),
            completed_sales=Count(
                "order",
                filter=Q(order__status="Completed"),
                distinct=True,
            ),
            total_revenue=Coalesce(
                Sum("order__total_price", filter=Q(order__status="Completed")),
                Decimal("0.00"),
            ),
        )
        .order_by("-completed_sales", "-total_listings", "textbook__subject")
    )
    recent_sales = (
        completed_orders_qs.select_related("buyer", "listing__textbook", "listing__seller")
        .order_by("-id")[:5]
    )

    context = {
        "total_listings": total_listings,
        "available_listings": available_listings,
        "pending_orders": pending_orders,
        "completed_sales_count": completed_sales_count,
        "total_revenue": total_revenue,
        "subject_summary": subject_summary,
        "recent_sales": recent_sales,
    }
    return render(request, "dashboard.html", context)



def listing_list(request):
    # Base queryset: only show Available listings and join related textbook/seller data
    listings = (
        Listing.objects.filter(status="Available")
        .select_related("textbook", "seller")
        .order_by("-id")
    )

    q = request.GET.get("q", "").strip()
    subject = request.GET.get("subject", "").strip()
    condition = request.GET.get("condition", "").strip()

   
    if q:
        listings = listings.filter(
            Q(textbook__title__icontains=q)
            | Q(textbook__author__icontains=q)
            | Q(textbook__isbn__icontains=q)
        )
    if subject:
        listings = listings.filter(textbook__subject__iexact=subject)
    if condition:
        listings = listings.filter(condition__iexact=condition)
    subjects = (
        Textbook.objects.values_list("subject", flat=True)
        .distinct()
        .order_by("subject")
    )

    context = {
        "listings": listings,
        "subjects": subjects,
        "q": q,
        "selected_subject": subject,
        "selected_condition": condition,
    }
    return render(request, "listings/list.html", context)
