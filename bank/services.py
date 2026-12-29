import secrets
from decimal import Decimal, InvalidOperation
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.db.models import F, Sum
from django.utils import timezone
from .models import User, Transaction, new_ref

def check_pin(pin):
    if not (len(pin) == 4 and pin.isascii() and pin.isdigit()):
        raise ValueError("PIN must be exactly 4 digits.")

def parse_amount(text):
    try:
        d = Decimal(text)
        if not d.is_finite() or not 0 < d <= 100000 or d != d.quantize(Decimal("0.01")):
            raise ValueError
    except (InvalidOperation, ValueError):
        raise ValueError("Enter an amount from ₹0.01 to ₹1,00,000.")
    return int(d * 100)

@transaction.atomic
def create_customer(data, balance=0, number=None):
    name, phone, pin = data.get("full_name", "").strip(), data.get("phone", ""), data.get("pin", "")
    email = data.get("email", "").strip().lower()
    try:
        validate_email(email)
    except ValidationError:
        raise ValueError("Enter a valid email.")
    if not 2 <= len(name) <= 80 or not (len(phone) == 10 and phone.isdecimal()):
        raise ValueError("Enter your name and a 10-digit phone number.")
    check_pin(pin)
    if User.objects.filter(email=email).exists():
        raise ValueError("That email is already registered.")
    u = User(account_number=number or str(secrets.randbelow(9 * 10**9) + 10**9),
             full_name=name, email=email, phone=phone, balance=balance)
    u.set_password(pin)
    u.save()
    if balance:
        Transaction.objects.create(account=u, transaction_type="Deposit", amount=balance, description="Opening balance")
    return u

def verify_pin(user, pin):
    """Check a PIN, counting failures and locking after three."""
    if user.account_status != "active":
        return False
    row = User.objects.filter(pk=user.pk)
    if user.check_password(pin):
        row.update(failed_attempts=0)
        return True
    row.update(failed_attempts=F("failed_attempts") + 1)
    row.filter(failed_attempts__gte=3).update(account_status="locked")
    return False

def debit(user, paise):
    if not User.objects.filter(pk=user.pk, account_status="active", balance__gte=paise).update(balance=F("balance") - paise):
        raise ValueError("Insufficient balance.")

@transaction.atomic
def perform(kind, user, paise, receiver=""):
    def log(account, label, text, ref):
        return Transaction.objects.create(account=account, transaction_type=label, amount=paise,
                                          description=text, reference_number=ref)
    ref = new_ref()
    if kind == "deposit":
        User.objects.filter(pk=user.pk).update(balance=F("balance") + paise)
        return log(user, "Deposit", "Cash deposit", ref)
    if kind == "withdraw":
        if paise % 10000:
            raise ValueError("Withdraw in multiples of ₹100.")
        debit(user, paise)
        today = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
        used = Transaction.objects.filter(account=user, transaction_type="Withdrawal", status="Success",
                                          transaction_date__gte=today).aggregate(s=Sum("amount"))["s"] or 0
        if used + paise > settings.DAILY_LIMIT:
            raise ValueError("This exceeds your ₹20,000 daily withdrawal limit.")
        return log(user, "Withdrawal", "Cash withdrawal", ref)
    to = User.objects.filter(account_number=receiver.strip(), account_status="active", is_staff=False).first()
    if not to or to.pk == user.pk:
        raise ValueError("Enter another active account number.")
    debit(user, paise)
    User.objects.filter(pk=to.pk).update(balance=F("balance") + paise)
    log(to, "Transfer in", f"From ••••{user.account_number[-4:]}", ref)
    return log(user, "Transfer out", f"To ••••{to.account_number[-4:]}", ref)
