from django.core.management.base import BaseCommand
from bank.models import User
from bank.services import create_customer

class Command(BaseCommand):
    def handle(self, *args, **kwargs):
        if User.objects.exists():
            return
        admin = User(account_number="admin", full_name="Bank Admin", email="admin@example.com", is_staff=True)
        admin.set_password("Admin@123")
        admin.save()
        for i, (name, pin, paise) in enumerate([("Aarav Sharma", "1234", 5000000), ("Priya Verma", "5678", 2500000)], 1):
            create_customer({"full_name": name, "email": f"user{i}@example.com", "phone": f"900000000{i}", "pin": pin},
                            paise, f"100000000{i}")
        self.stdout.write("Demo accounts created.")
