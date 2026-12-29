from functools import wraps
from django.contrib import messages
from django.contrib.auth import login, logout, update_session_auth_hash
from django.http import JsonResponse
from django.shortcuts import render, redirect, get_object_or_404
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from .models import User, Transaction
from .services import check_pin, parse_amount, create_customer, verify_pin, perform

def role(staff):
    def decorator(view):
        @never_cache
        @wraps(view)
        def wrapped(request, **kw):
            u = request.user
            if not u.is_authenticated or u.is_staff != staff or u.account_status != "active":
                return redirect("admin_login" if staff else "login")
            return view(request, **kw)
        return wrapped
    return decorator

customer, staff_only = role(False), role(True)

def index(request):
    return render(request, "index.html")

def register(request):
    if request.method == "POST":
        try:
            u = create_customer(request.POST)
            messages.success(request, f"Account created. Your account number is {u.account_number}. Save it now.")
            return redirect("login")
        except ValueError as e:
            messages.error(request, str(e))
    return render(request, "register.html")

def login_view(request, staff=False):
    if request.method == "POST":
        u = User.objects.filter(account_number=request.POST.get("username", ""), is_staff=staff).first()
        secret = request.POST.get("password", "")
        if u and verify_pin(u, secret):
            login(request, u)
            return redirect("admin" if staff else "dashboard")
        messages.error(request, "Login failed. Three wrong attempts lock the account.")
    return render(request, "login.html", {"staff": staff})

@require_POST
def logout_view(request):
    logout(request)
    return redirect("index")

@customer
def dashboard(request):
    return render(request, "dashboard.html", {"rows": Transaction.objects.filter(account=request.user)[:5]})

@customer
def balance(request):
    return render(request, "balance.html")

@customer
def api_balance(request):
    return JsonResponse({"balance": f"{request.user.balance / 100:.2f}", "account": "••••" + request.user.account_number[-4:]})

@customer
def operation(request, kind):
    label = {"withdraw": "Withdrawal", "deposit": "Deposit", "transfer": "Transfer"}[kind]
    if request.method == "POST":
        paise = 0
        try:
            paise = parse_amount(request.POST.get("custom") or request.POST.get("amount", ""))
            t = perform(kind, request.user, paise, request.POST.get("receiver", ""))
            messages.success(request, f"{label} successful.")
            return redirect("receipt", tid=t.id)
        except ValueError as e:
            if paise:
                Transaction.objects.create(account=request.user, transaction_type=label, amount=paise,
                                           description=str(e), status="Failed")
            messages.error(request, str(e))
    return render(request, "operation.html", {"kind": kind, "title": label, "amounts": [500, 1000, 2000, 5000]})

@customer
def statement(request):
    full = "all" in request.GET
    rows = Transaction.objects.filter(account=request.user)
    return render(request, "statement.html", {"rows": rows if full else rows[:10],
                  "title": "Transaction history" if full else "Mini statement"})

@customer
def receipt(request, tid):
    t = get_object_or_404(Transaction, id=tid, account=request.user)
    return render(request, "statement.html", {"rows": [t], "title": "Transaction receipt"})

@customer
def change_pin(request):
    if request.method == "POST":
        old, new = request.POST.get("old_pin", ""), request.POST.get("new_pin", "")
        try:
            check_pin(new)
            if new != request.POST.get("confirm_pin") or new == old:
                raise ValueError("New PINs must match and differ from the old PIN.")
            if not verify_pin(request.user, old):
                raise ValueError("Old PIN is wrong.")
            request.user.set_password(new)
            request.user.save(update_fields=["password"])
            update_session_auth_hash(request, request.user)
            messages.success(request, "PIN changed.")
            return redirect("dashboard")
        except ValueError as e:
            messages.error(request, str(e))
    return render(request, "change_pin.html")

@staff_only
def admin_dashboard(request):
    return render(request, "admin.html", {"users": User.objects.filter(is_staff=False),
                  "rows": Transaction.objects.select_related("account"), "owner": True})

@require_POST
@staff_only
def admin_create(request):
    try:
        amount = request.POST.get("balance")
        u = create_customer(request.POST, parse_amount(amount) if amount else 0)
        messages.success(request, f"Account {u.account_number} created.")
    except ValueError as e:
        messages.error(request, str(e))
    return redirect("admin")

@require_POST
@staff_only
def manage(request, uid):
    u = get_object_or_404(User, pk=uid, is_staff=False)
    try:
        if request.POST.get("action") == "toggle":
            u.account_status = "blocked" if u.account_status == "active" else "active"
        else:
            check_pin(request.POST.get("pin", ""))
            u.set_password(request.POST["pin"])
        u.failed_attempts = 0
        u.save(update_fields=["account_status", "password", "failed_attempts"])
        messages.success(request, "Account updated.")
    except ValueError as e:
        messages.error(request, str(e))
    return redirect("admin")
