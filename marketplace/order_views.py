"""Purchase requests, sales, and a student's downloadable order history."""

import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from .models import Listing, Order, Review


@login_required
def order_list(request):
    me = request.user
    bought_orders = Order.objects.filter(buyer=me).select_related("listing__textbook", "listing__user")
    sold_orders = Order.objects.filter(listing__user=me).select_related("listing__textbook", "buyer")
    return render(request, "orders/list.html", {"bought_orders": bought_orders, "sold_orders": sold_orders})


@login_required
@require_GET
@never_cache
def order_export(request):
    student_id = request.user.pk
    orders = (Order.objects.filter(Q(buyer_id=student_id) | Q(listing__user_id=student_id))
              .order_by("-purchase_date", "-pk")
              .values_list("pk", "buyer_id", "listing__textbook__title", "purchase_date", "total_price", "status"))
    response = HttpResponse(content_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": 'attachment; filename="textbook-orders.csv"'})
    writer = csv.writer(response)
    writer.writerow(["Order", "Activity", "Textbook", "Date (New York)", "Total (USD)", "Status"])
    for pk, buyer_id, title, date, total, status in orders:
        # Keep student-entered titles as text when the file is opened in a spreadsheet.
        if title.lstrip().startswith(("=", "+", "-", "@")) or title.startswith(("\t", "\r", "\n")):
            title = "'" + title
        writer.writerow([pk, "Purchase" if buyer_id == student_id else "Sale", title,
                         date.isoformat(sep=" ", timespec="seconds") if date else "", f"{total:.2f}", status])
    return response


@login_required
def order_detail(request, pk):
    order = get_object_or_404(Order.objects.select_related("buyer", "listing__textbook", "listing__user"), pk=pk)
    if request.user.pk not in (order.buyer_id, order.listing.user_id):
        messages.error(request, "You can only view your own orders.")
        return redirect("order_list")
    return render(request, "orders/detail.html", {
        "order": order,
        "has_reviewed": Review.objects.filter(order=order).exists(),
    })


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def order_create(request, listing_pk):
    listings = Listing.objects.select_related("textbook", "user")
    if request.method == "POST":
        listings = listings.select_for_update(of=("self",))
    listing = get_object_or_404(listings, pk=listing_pk)
    if listing.user_id == request.user.pk:
        messages.error(request, "You cannot buy your own listing.")
        return redirect("listing_detail", pk=listing.pk)
    if listing.status != Listing.AVAILABLE or Order.objects.filter(listing=listing).exists():
        messages.error(request, "Sorry, this listing is no longer available.")
        return redirect("listing_detail", pk=listing.pk)
    if request.method == "GET":
        return render(request, "orders/confirm.html", {"listing": listing})

    order = Order.objects.create(buyer=request.user, listing=listing, total_price=listing.price,
                                 status=Order.PENDING)
    listing.status = Listing.PENDING
    listing.save(update_fields=["status"])
    messages.success(request, "Your purchase request is pending.")
    return redirect("order_detail", pk=order.pk)


@login_required
@require_POST
@transaction.atomic
def confirm_order(request, pk):
    order = get_object_or_404(Order.objects.select_related("listing").select_for_update(), pk=pk)
    if order.listing.user_id != request.user.pk:
        messages.error(request, "Only the seller can confirm a sale.")
        return redirect("order_list")
    if order.status != Order.PENDING:
        messages.info(request, "This order is already closed.")
        return redirect("order_detail", pk=order.pk)
    order.status = Order.COMPLETED
    order.save(update_fields=["status"])
    order.listing.status = Listing.SOLD
    order.listing.save(update_fields=["status"])
    messages.success(request, "Sale confirmed.")
    return redirect("order_detail", pk=order.pk)


@login_required
@require_POST
@transaction.atomic
def cancel_order(request, pk):
    order = get_object_or_404(Order.objects.select_related("listing").select_for_update(), pk=pk)
    listing = order.listing
    if request.user.pk not in (order.buyer_id, listing.user_id):
        messages.error(request, "You can only cancel your own request.")
        return redirect("order_list")
    if order.status != Order.PENDING:
        messages.error(request, "Only a pending request can be cancelled.")
        return redirect("order_detail", pk=order.pk)
    # orders.listing_id is unique. Removing the pending request frees this copy for another buyer.
    order.delete()
    listing.status = Listing.AVAILABLE
    listing.save(update_fields=["status"])
    messages.success(request, "Request cancelled. The book is available again.")
    return redirect("listing_detail", pk=listing.pk)
