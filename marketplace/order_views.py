"""
Order views: a buyer's purchase requests and a seller's sales.

Reading orders is here. Writing them (placing an order, a seller confirming or cancelling
a sale) is Part 4: each of those changes two tables at once, so each runs in a transaction.
"""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render

from .models import Listing, Order, Review


@login_required
def order_list(request):
    """My orders: what I bought, and what others bought from me (orders JOIN listings JOIN textbooks JOIN users)."""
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
    
    """
    GET: Render the 'Confirm your purchase' page.
    POST: Atomically lock the listing, verify it is still Available,
          create a Pending order, and mark the listing as Pending.
    """
    if request.method == "GET":
        listing = get_object_or_404(Listing, pk=listing_id)

        # Prevent sellers from buying their own listing
        if listing.seller == request.user:
            messages.error(request, "You cannot purchase your own listing.")
            return redirect("listings:detail", pk=listing.pk)

        if listing.status != "Available":
            messages.error(request, "This listing is no longer available.")
            return redirect("listings:detail", pk=listing.pk)

        return render(request, "orders/confirm.html", {"listing": listing})

    if request.method == "POST":
        with transaction.atomic():
            listing = get_object_or_404(
                Listing.objects.select_for_update(),
                pk=listing_id,
            )

            if listing.seller == request.user:
                messages.error(request, "You cannot purchase your own listing.")
                return redirect("listings:detail", pk=listing.pk)

            if listing.status != "Available":
                messages.error(
                    request,
                    "Sorry, this listing was just reserved or sold.",
                )
                return redirect("listings:detail", pk=listing.pk)

            order = Order.objects.create(
                buyer=request.user,
                listing=listing,
                total_price=listing.price,
                status="Pending",
            )
            listing.status = "Pending"
            listing.save(update_fields=["status"])

        messages.success(request, "Order placed! Your purchase is now pending.")
        return redirect("orders:detail", pk=order.pk)

    return redirect("listings:detail", pk=listing_id)
    '''
     if request.method == "POST":
        with transaction.atomic():
            # 1. Lock the row until the transaction finishes
            listing = get_object_or_404(
                Listing.objects.select_for_update(), 
                pk=listing_pk
            )
            # Check if it is still available (preventing race conditions)
            if listing.status != "Available":  # Or Listing.Status.AVAILABLE
                messages.error(request, "Sorry, this listing is no longer available.")
                return redirect("listing_detail", pk=listing.pk)
            order = Order.objects.create(
                buyer=request.user,
                listing=listing,
                total_price=listing.price,
                status="Pending",  # Or Order.Status.PENDING
            )
            listing.status = "Pending"
            listing.save(update_fields=["status"])

        # Redirect outside the atomic block after the transaction commits
        messages.success(request, "Your order has been placed!")
        return redirect("order_detail", pk=order.pk)
    '''
    # GET: Render the "Confirm your purchase" page (no row lock needed here)
    listing = get_object_or_404(Listing, pk=listing_pk)
    return render(request, "orders/order_confirm.html", {"listing": listing})
    """
    GET: the "Confirm your purchase" page.

    POST (Part 4): place the order in one transaction (transaction.atomic):
      1. lock the listing row (select_for_update) and check it is still Available,
      2. INSERT the order: buyer = request.user, total_price = listing.price, status Pending,
      3. UPDATE the listing's status to Pending,
    so the order and the listing change together or not at all.
    """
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


def create_order(request, listing_id):
    if request.method == "GET":
        listing = get_object_or_404(Listing, pk=listing_id)
        
        if listing.seller == request.user:
            messages.error(request, "You cannot purchase your own listing.")
            return redirect("listings:detail", pk=listing.pk)

        if listing.status != "Available":
            messages.error(request, "This listing is no longer available.")
            return redirect("listings:detail", pk=listing.pk)

        return render(request, "orders/confirm.html", {"listing": listing})

    if request.method == "POST":
        with transaction.atomic():
            # 1. Lock the listing row until the transaction commits/rolls back
            listing = get_object_or_404(
                Listing.objects.select_for_update(),
                pk=listing_id,
            )

            # Re-check ownership and availability inside the lock
            if listing.seller == request.user:
                messages.error(request, "You cannot purchase your own listing.")
                return redirect("listings:detail", pk=listing.pk)

            if listing.status != "Available":
                messages.error(
                    request,
                    "Sorry, this listing was just reserved or sold.",
                )
                return redirect("listings:detail", pk=listing.pk)
            order = Order.objects.create(
                buyer=request.user,
                listing=listing,
                total_price=listing.price,
                status="Pending",
            )
            listing.status = "Pending"
            listing.save(update_fields=["status"])

        messages.success(request, "Order placed! Your purchase is now pending.")
        return redirect("orders:detail", pk=order.pk)

    return redirect("listings:detail", pk=listing_id)



@login_required
@require_POST
def confirm_order(request, order_id):
    with transaction.atomic():
        order = get_object_or_404(
            Order.objects.select_for_update(),
            pk=order_id,
        )
        listing = get_object_or_404(
            Listing.objects.select_for_update(),
            pk=order.listing_id,
        )

        # Only the seller can confirm the sale
        if listing.seller != request.user:
            messages.error(request, "Only the seller can confirm this sale.")
            return redirect("orders:detail", pk=order.pk)

        if order.status != "Pending":
            messages.error(request, "Only pending orders can be confirmed.")
            return redirect("orders:detail", pk=order.pk)

        order.status = "Completed"
        order.save(update_fields=["status"])

        listing.status = "Sold"
        listing.save(update_fields=["status"])

    messages.success(request, "Sale confirmed! The listing is now marked as Sold.")
    return redirect("orders:detail", pk=order.pk)


@login_required
@require_POST
def cancel_order(request, order_id):
    with transaction.atomic():
        order = get_object_or_404(
            Order.objects.select_for_update(),
            pk=order_id,
        )
        listing = get_object_or_404(
            Listing.objects.select_for_update(),
            pk=order.listing_id,
        )
        if request.user != order.buyer and request.user != listing.seller:
            messages.error(request, "You do not have permission to cancel this order.")
            return redirect("orders:detail", pk=order.pk)

        if order.status != "Pending":
            messages.error(request, "Completed orders cannot be cancelled.")
            return redirect("orders:detail", pk=order.pk)

        listing.status = "Available"
        listing.save(update_fields=["status"])

    messages.info(request, "Order cancelled. The listing is Available again.")
    return redirect("listings:detail", pk=listing.pk)
