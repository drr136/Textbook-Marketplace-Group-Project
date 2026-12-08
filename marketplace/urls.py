"""URL names follow templates/PAGES.md, so every {% url '...' %} in the templates resolves."""

from django.contrib.auth import views as auth_views
from django.urls import path

from . import order_views, views
from .forms import LoginForm

urlpatterns = [
    # listings: the core record, full CRUD
    path("", views.listing_list, name="listing_list"),
    path("listings/new/", views.listing_create, name="listing_create"),
    path("listings/<int:pk>/", views.listing_detail, name="listing_detail"),
    path("listings/<int:pk>/edit/", views.listing_update, name="listing_update"),
    path("listings/<int:pk>/delete/", views.listing_delete, name="listing_delete"),
    path("textbooks/new/", views.textbook_create, name="textbook_create"),

    # accounts
    path("accounts/register/", views.register, name="register"),
    path("accounts/login/", auth_views.LoginView.as_view(
        template_name="accounts/login.html", authentication_form=LoginForm,
        redirect_authenticated_user=True), name="login"),
    path("accounts/logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("users/<int:pk>/", views.profile, name="profile"),

    # orders
    path("listings/<int:listing_pk>/buy/", order_views.order_create, name="order_create"),
    path("orders/", order_views.order_list, name="order_list"),
    path("orders/history.csv", order_views.order_export, name="order_export"),
    path("orders/<int:pk>/confirm/", order_views.confirm_order, name="confirm_order"),
    path("orders/<int:pk>/cancel/", order_views.cancel_order, name="cancel_order"),
    path("orders/<int:pk>/", order_views.order_detail, name="order_detail"),
    path("orders/<int:order_pk>/review/", views.review_create, name="review_create"),

    # messages
    path("messages/", views.inbox, name="inbox"),
    path("messages/<int:listing_pk>/<int:user_pk>/", views.message_thread, name="message_thread"),

    path("dashboard/", views.dashboard, name="dashboard"),
]
