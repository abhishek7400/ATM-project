<<<<<<< HEAD
# ATM-project
A Python and Django-based web application developed using the Django framework. This project provides a structured foundation for building and managing a dynamic web application.
=======
# NavyBank ATM, Django version (simulated, no real money)

    python -m venv venv
    venv\Scripts\activate        # macOS/Linux: source venv/bin/activate
    pip install -r requirements.txt
    python manage.py migrate
    python manage.py seed
    python manage.py runserver   # http://127.0.0.1:8000
Tests: `python manage.py test`

| Role | Login | PIN / password |
|---|---|---|
| Customer | 1000000001 | 1234 |
| Customer | 1000000002 | 5678 |
| Admin (/admin/login/) | admin | Admin@123 |

Daily withdrawal limit ₹20,000. Three wrong attempts lock an account. An admin can unblock customers.
Admins are users with is_staff=True in the users table. The admin panel is custom, not Django's built-in one.
Bootstrap loads from a CDN. For deployment set SECRET_KEY, DEBUG=0, HTTPS=1, ALLOWED_HOSTS and serve static files separately.

## Test cases
Deposit/withdraw/transfer update balances; bad or unaffordable amounts and over-limit withdrawals are rejected;
register and PIN change succeed; three wrong PINs lock; admin can create and block; missing CSRF token gives 403.
>>>>>>> 8c3a8a9 (build a ATM project)
