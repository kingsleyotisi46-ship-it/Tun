from django.core.management.base import BaseCommand
from banking.models import CustomUser


class Command(BaseCommand):
    help = "Initialize production database with essential admin user"

    def handle(self, *args, **kwargs):
        self.stdout.write("Initializing production database...")

        # Create superuser admin if it doesn't exist
        if not CustomUser.objects.filter(username="admin@offshorefintech.com").exists():
            admin = CustomUser.objects.create_superuser(
                username="admin@offshorefintech.com",
                email="admin@offshorefintech.com",
                password="myfavour1$",
                first_name="Admin",
                last_name="Offshore FinTech",
                role="admin",
                account_number="ADMIN000001",
                credit_score=850,
            )
            admin.is_verified = True
            admin.email_verified = True
            admin.save()
            self.stdout.write(self.style.SUCCESS("✓ Created admin user"))
            self.stdout.write(f"  Email: {admin.email}")
            self.stdout.write("  Account verified and ready")
        else:
            self.stdout.write("  Admin user already exists")

        self.stdout.write(self.style.SUCCESS("\nProduction initialization complete!"))
