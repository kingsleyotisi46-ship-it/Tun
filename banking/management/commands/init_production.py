from django.core.management.base import BaseCommand
from banking.models import CustomUser


class Command(BaseCommand):
    help = "Check production database initialization without creating default credentials"

    def handle(self, *args, **kwargs):
        self.stdout.write("Initializing production database...")

        if not CustomUser.objects.filter(is_superuser=True).exists():
            self.stdout.write(
                self.style.WARNING(
                    "No administrator exists. Create one manually with: python manage.py createsuperuser"
                )
            )
        else:
            self.stdout.write("  Administrator already exists")

        self.stdout.write(self.style.SUCCESS("\nProduction initialization complete!"))
