import os

from django.core.management.base import BaseCommand
from banking.models import CustomUser


class Command(BaseCommand):
    help = "Update admin user credentials"

    def handle(self, *args, **options):
        email = "support@offshorebank.us"
        password = os.environ.get("ADMIN_INITIAL_PASSWORD")
        if not password:
            raise ValueError("Set ADMIN_INITIAL_PASSWORD to update admin credentials.")
        
        try:
            # Try to find existing admin user
            admin = CustomUser.objects.filter(role="admin").first()
            
            if admin:
                # Update existing admin
                admin.username = email
                admin.email = email
                admin.set_password(password)
                admin.is_staff = True
                admin.is_superuser = True
                admin.is_verified = True
                admin.email_verified = True
                admin.save()
                self.stdout.write(
                    self.style.SUCCESS(f"✅ Admin user updated: {email}")
                )
            else:
                # Create new admin
                admin = CustomUser.objects.create_superuser(
                    username=email,
                    email=email,
                    password=password,
                    first_name="Admin",
                    last_name="Offshore FinTech",
                    role="admin",
                )
                admin.is_verified = True
                admin.email_verified = True
                admin.account_number = "ADMIN000001"
                admin.save()
                self.stdout.write(
                    self.style.SUCCESS(f"✅ Admin user created: {email}")
                )
            
            self.stdout.write(self.style.SUCCESS(f"Email: {email}"))
            self.stdout.write(self.style.SUCCESS("Admin password updated securely."))
            
        except Exception as e:
            self.stdout.write(self.style.ERROR(f"❌ Error: {str(e)}"))
