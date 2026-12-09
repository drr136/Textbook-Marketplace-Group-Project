from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from .forms import ListingForm, ListingUpdateForm, MessageForm, RegisterForm, ReviewForm, TextbookForm
from .models import Listing, Message, Order, Review, User


def _reviews_of(seller):
    reviews = seller.reviews_received.select_related("reviewer")
    return list(reviews), reviews.aggregate(avg=Avg("rating"))["avg"]


def register(request):
    if request.user.is_authenticated:
        return redirect("listing_list")
    form = RegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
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


def listing_list(request):
    listings = Listing.objects.filter(status=Listing.AVAILABLE).select_related("textbook", "user")
    query = request.GET.get("q", "").strip()
    subject = request.GET.get("subject", "").strip()
    condition = request.GET.get("condition", "").strip()
    if query:
        listings = listings.filter(Q(textbook__title__icontains=query)
                                   | Q(textbook__author__icontains=query)
                                   | Q(textbook__isbn__icontains=query))
    if subject:
        listings = listings.filter(textbook__subject__iexact=subject)
    if condition:
        listings = listings.filter(condition__iexact=condition)
    return render(request, "listings/list.html", {
        "listings": listings.order_by("-date_listed", "-pk"),
        "conditions": Listing.CONDITIONS,
        "selected_condition": condition,
    })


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
        listing.user = request.user
        listing.status = Listing.AVAILABLE
        listing.save()
        messages.success(request, "Your listing is live.")
        return redirect("listing_detail", pk=listing.pk)
    return render(request, "listings/form.html", {"form": form})


def _listing_for_change(request, pk):
    listings = Listing.objects.select_related("textbook")
    if request.method == "POST":
        listings = listings.select_for_update(of=("self",))
    return get_object_or_404(listings, pk=pk)


def _refuse_change(request, listing):
    if listing.user_id != request.user.pk:
        messages.error(request, "You can only change your own listings.")
        return redirect("listing_detail", pk=listing.pk)
    if Order.objects.filter(listing=listing).exists():
        messages.error(request, "This listing already has an order, so it can no longer be edited or deleted.")
        return redirect("listing_detail", pk=listing.pk)
    return None


@login_required
@transaction.atomic
def listing_update(request, pk):
    listing = _listing_for_change(request, pk)
    refused = _refuse_change(request, listing)
    if refused:
        return refused
    form = ListingUpdateForm(request.POST or None, instance=listing)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your listing was updated.")
        return redirect("listing_detail", pk=listing.pk)
    return render(request, "listings/form.html", {"form": form, "listing": listing})


@login_required
@transaction.atomic
def listing_delete(request, pk):
    listing = _listing_for_change(request, pk)
    refused = _refuse_change(request, listing)
    if refused:
        return refused
    if request.method == "POST":
        listing.delete()
        messages.success(request, f"Your listing for {listing.textbook.title} was deleted.")
        return redirect("profile", pk=request.user.pk)
    return render(request, "listings/confirm_delete.html", {"listing": listing})


@login_required
def textbook_create(request):
    form = TextbookForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        textbook = form.save()
        messages.success(request, f"Added {textbook.title}. Now set your price and condition.")
        return redirect(f"{reverse('listing_create')}?textbook={textbook.pk}")
    return render(request, "textbooks/form.html", {"form": form})


@login_required
def inbox(request):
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
        messages.error(request, "You can only message the seller of this listing.")
        return redirect("listing_detail", pk=listing.pk)

    form = MessageForm(request.POST or None)
    if request.method == "POST":
        if form.is_valid():
            Message.objects.create(sender=me, receiver=other_user, listing=listing,
                                   message_text=form.cleaned_data["message_text"])
            return redirect("message_thread", listing_pk=listing.pk, user_pk=other_user.pk)
        for error in form.errors.get("message_text", []):
            messages.error(request, error)

    chat_messages = (Message.objects.filter(listing=listing)
                     .filter(Q(sender=me, receiver=other_user) | Q(sender=other_user, receiver=me))
                     .select_related("sender"))
    return render(request, "messages/thread.html", {
        "chat_messages": chat_messages, "listing": listing, "other_user": other_user, "form": form,
    })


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
        review.reviewed_user = order.listing.user
        review.order = order
        try:
            with transaction.atomic():
                review.save()
        except IntegrityError:
            messages.info(request, "You have already reviewed this order.")
            return redirect("order_detail", pk=order.pk)
        messages.success(request, f"Thanks! Your review of {order.listing.user.first_name} is posted.")
        return redirect("order_detail", pk=order.pk)
    return render(request, "reviews/form.html", {"form": form, "order": order})


# ---------------------------------------------------------------- dashboard
def dashboard(request):
    completed = Order.objects.filter(status=Order.COMPLETED)
    completed_sale = Q(order__status=Order.COMPLETED)
    by_subject = (
        Listing.objects.values("textbook__subject")
        .annotate(
            total_listings=Count("pk"),
            available_listings=Count("pk", filter=Q(status=Listing.AVAILABLE)),
            completed_sales=Count("order", filter=completed_sale),
            total_revenue=Sum("order__total_price", filter=completed_sale, default=0),
        )
        .order_by("-completed_sales", "-total_listings", "textbook__subject")
    )
    return render(request, "dashboard.html", {
        "total_listings": Listing.objects.count(),
        "available_listings": Listing.objects.filter(status=Listing.AVAILABLE).count(),
        "pending_orders": Order.objects.filter(status=Order.PENDING).count(),
        "completed_sales_count": completed.count(),
        "total_revenue": completed.aggregate(total=Sum("total_price", default=0))["total"],
        "subject_summary": by_subject,
        "recent_sales": completed.select_related("buyer", "listing__textbook")
                                 .order_by("-purchase_date", "-pk")[:5],
    })
