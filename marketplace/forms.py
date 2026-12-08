"""
Forms: what users type, checked before anything is written to the database.

Each form gives the user a readable message when the input is wrong. The database's own
constraints (CHECK, UNIQUE, NOT NULL in schema.sql) stay the last line of protection.
"""

import re

from django import forms
from django.contrib.auth import password_validation
from django.contrib.auth.forms import AuthenticationForm

from .models import Listing, Message, Review, Textbook, User


class RegisterForm(forms.ModelForm):
    password1 = forms.CharField(label="Password", strip=False, widget=forms.PasswordInput,
                                help_text=password_validation.password_validators_help_text_html())
    password2 = forms.CharField(label="Confirm password", strip=False, widget=forms.PasswordInput)

    class Meta:
        model = User
        fields = ["first_name", "last_name", "email"]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        # users.email is UNIQUE; check case-insensitively so A@x.edu and a@x.edu are one account.
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists. Try logging in.")
        return email

    def clean(self):
        cleaned = super().clean()
        p1, p2 = cleaned.get("password1"), cleaned.get("password2")
        if p1 and p2 and p1 != p2:
            self.add_error("password2", "The two passwords do not match.")
        elif p1:
            # Django's password rules: long enough, not too common, not all digits, not like your name.
            user = User(email=cleaned.get("email", ""), first_name=cleaned.get("first_name", ""),
                        last_name=cleaned.get("last_name", ""))
            try:
                password_validation.validate_password(p1, user)
            except forms.ValidationError as error:
                self.add_error("password1", error)
        return cleaned

    def save(self, commit=True):
        user = super().save(commit=False)
        user.set_password(self.cleaned_data["password1"])  # store the hash, not the password
        if commit:
            user.save()
        return user


class LoginForm(AuthenticationForm):
    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "That email and password don't match an account. Please try again.",
    }


class ListingForm(forms.ModelForm):
    """Create a listing. The seller and the status are set by the view, not typed by the user."""

    class Meta:
        model = Listing
        fields = ["textbook", "price", "condition", "description"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["textbook"].empty_label = "Choose a textbook"
        self.fields["condition"].choices = [("", "Choose a condition")] + Listing.CONDITIONS

    def clean_price(self):
        price = self.cleaned_data["price"]
        # Same rule as CHECK (price >= 0) in schema.sql, but with a message instead of an error page.
        if price < 0:
            raise forms.ValidationError("Price cannot be negative. Enter 0 or more.")
        return price


class ListingUpdateForm(ListingForm):
    """Edit a listing: the same fields, plus the status."""

    class Meta(ListingForm.Meta):
        fields = ListingForm.Meta.fields + ["status"]


class TextbookForm(forms.ModelForm):
    class Meta:
        model = Textbook
        fields = ["title", "author", "isbn", "edition", "subject"]
        help_texts = {"isbn": "Optional. 10 or 13 digits; dashes and spaces are fine.",
                      "edition": "Optional, e.g. 8th", "subject": "Optional, e.g. Calculus"}

    def clean_isbn(self):
        isbn = self.cleaned_data.get("isbn")
        if not isbn:
            return None  # NULL in the database; UNIQUE allows many textbooks without an ISBN
        isbn = re.sub(r"[\s-]", "", isbn).upper()
        if not re.fullmatch(r"\d{13}|\d{9}[\dX]", isbn):
            raise forms.ValidationError("Enter a 10- or 13-digit ISBN, e.g. 978-0-13-468599-1.")
        return isbn  # the UNIQUE check then runs on this cleaned value


class MessageForm(forms.ModelForm):
    class Meta:
        model = Message
        fields = ["message_text"]
        labels = {"message_text": "Message"}
        widgets = {"message_text": forms.TextInput(attrs={"placeholder": "Write a message...",
                                                          "autocomplete": "off"})}
        error_messages = {"message_text": {"required": "Type a message before sending."}}

    def clean_message_text(self):
        text = self.cleaned_data["message_text"].strip()
        if len(text) > 1000:
            raise forms.ValidationError("Messages can be at most 1,000 characters.")
        return text


class ReviewForm(forms.ModelForm):
    class Meta:
        model = Review
        fields = ["rating", "review_text"]
        labels = {"review_text": "Comments (optional)"}
        widgets = {"review_text": forms.Textarea(attrs={"rows": 4})}
        error_messages = {"rating": {"required": "Choose a rating from 1 to 5."}}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rating"].choices = [("", "Choose a rating")] + Review.RATINGS
