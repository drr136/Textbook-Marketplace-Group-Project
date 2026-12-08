from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from .models import Listing, Order, Review


@login_required
def order_list(request):
    me = request.user
    bought_orders = Order.objects.filter(buyer=me).select_related("listing__textbook", "listing__user")
    sold_orders = Order.objects.filter(listing__user=me).select_related("listing__textbook", "buyer")
    return render(request, "orders/list.html", {"bought_orders": bought_orders, "sold_orders": sold_orders})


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
def order_create(request, listing_pk):
    listing = get_object_or_404(Listing.objects.select_related("textbook", "user"), pk=listing_pk)
    if listing.user_id == request.user.pk:
        messages.error(request, "You cannot buy your own listing.")
        return redirect("listing_detail", pk=listing.pk)
    if listing.status != Listing.AVAILABLE:
        messages.error(request, "Sorry, this listing is no longer available.")
        return redirect("listing_detail", pk=listing.pk)
    if request.method == "POST":
        messages.info(request, "Placing orders is not switched on yet.")
        return redirect("listing_detail", pk=listing.pk)
    return render(request, "orders/confirm.html", {"listing": listing})
