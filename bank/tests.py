from django.core.management import call_command
from django.test import TestCase, Client
from .models import User

class ATMTests(TestCase):
    def setUp(self):
        call_command("seed", verbosity=0)

    def login(self, pin="1234"):
        c = Client()
        c.post("/login/", {"username": "1000000001", "password": pin})
        return c

    def bal(self, n=1):
        return User.objects.get(account_number=f"100000000{n}").balance

    def test_money_and_pages(self):
        c = self.login()
        c.post("/deposit/", {"amount": "100"})
        c.post("/withdraw/", {"amount": "500"})
        c.post("/transfer/", {"receiver": "1000000002", "amount": "1000"})
        self.assertEqual((self.bal(), self.bal(2)), (4860000, 2600000))
        for url in ["dashboard/", "balance/", "statement/", "statement/?all=1", "receipt/3/", "api/balance/",
                    "withdraw/", "transfer/", "change-pin/"]:
            self.assertEqual(c.get("/" + url).status_code, 200, url)

    def test_invalid_and_daily_limit(self):
        c = self.login()
        for amount in ["-1", "0", "NaN", "abc", "1.001", "99999"]:
            c.post("/transfer/", {"receiver": "1000000002", "amount": amount})
        self.assertEqual(self.bal(), 5000000)
        c.post("/withdraw/", {"custom": "20000"})
        c.post("/withdraw/", {"amount": "500"})
        self.assertEqual(self.bal(), 3000000)

    def test_register_pin_and_lock(self):
        r = Client().post("/register/", {"full_name": "New", "email": "n@x.com", "phone": "9999999999", "pin": "1111"})
        self.assertEqual(r.status_code, 302)
        self.login().post("/change-pin/", {"old_pin": "1234", "new_pin": "4321", "confirm_pin": "4321"})
        self.assertEqual(self.login("4321").get("/dashboard/").status_code, 200)
        for _ in range(3):
            self.login("0000")
        self.assertEqual(self.login("4321").get("/dashboard/").status_code, 302)

    def test_admin_and_csrf(self):
        self.assertEqual(self.login().get("/admin/").status_code, 302)
        c = Client()
        c.post("/admin/login/", {"username": "admin", "password": "Admin@123"})
        c.post("/admin/create/", {"full_name": "Ravi", "email": "r@x.com", "phone": "9999999999", "pin": "2222", "balance": "50"})
        c.post(f"/admin/manage/{User.objects.get(account_number='1000000001').pk}/", {"action": "toggle"})
        self.assertContains(c.get("/admin/"), "r@x.com")
        self.assertEqual(self.login().get("/dashboard/").status_code, 302)
        self.assertEqual(Client(enforce_csrf_checks=True).post("/login/").status_code, 403)
