import secrets
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager
from django.db import models


def money(paise):
    return f"₹{paise / 100:,.2f}"


def new_ref():
    return "TXN" + secrets.token_hex(6).upper()


class User(AbstractBaseUser):  # "password" holds the hashed PIN
    account_number = models.CharField(max_length=10, unique=True)
    full_name = models.CharField(max_length=80)
    email = models.EmailField(unique=True)
    phone = models.CharField(max_length=10)
    balance = models.BigIntegerField(default=0)  # paise
    account_status = models.CharField(max_length=10, default="active")
    failed_attempts = models.PositiveIntegerField(default=0)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    USERNAME_FIELD = "account_number"
    objects = BaseUserManager()

    class Meta:
        db_table = "users"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(balance__gte=0), name="no_negative_balance"
            )
        ]

    @property
    def balance_display(self):
        return money(self.balance)

    @property
    def masked_account(self):
        return f"••••••{self.account_number[-4:]}"


class Transaction(models.Model):
    account = models.ForeignKey(User, on_delete=models.PROTECT)
    transaction_type = models.CharField(max_length=20)
    amount = models.BigIntegerField()  # paise
    transaction_date = models.DateTimeField(auto_now_add=True)
    description = models.CharField(max_length=150)
    status = models.CharField(max_length=10, default="Success")
    reference_number = models.CharField(
        max_length=20, db_index=True, default=new_ref
    )
    # AI & enhanced metadata
    category = models.CharField(max_length=30, default="General", db_index=True)
    risk_score = models.PositiveSmallIntegerField(default=0)  # 0-100
    risk_flag = models.CharField(max_length=120, blank=True, default="")
    note = models.CharField(max_length=100, blank=True, default="")

    class Meta:
        db_table = "transactions"
        ordering = ["-id"]

    @property
    def amount_display(self):
        return money(self.amount)

    @property
    def risk_level(self):
        if self.risk_score >= 70:
            return "High"
        if self.risk_score >= 35:
            return "Medium"
        return "Low"

    @property
    def is_credit(self):
        return self.transaction_type in ("Deposit", "Transfer in")


class AIMessage(models.Model):
    ROLE_CHOICES = [("user", "User"), ("assistant", "Assistant")]

    account = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="ai_messages"
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES)
    content = models.TextField()
    engine = models.CharField(max_length=30, blank=True, default="local")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "ai_messages"
        ordering = ["id"]
