# Generated for Google Authenticator-compatible TOTP.
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("banking", "0019_account_number_uniqueness")]

    operations = [
        migrations.AddField(
            model_name="customuser",
            name="totp_secret_encrypted",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddField(
            model_name="customuser",
            name="totp_enabled",
            field=models.BooleanField(default=False),
        ),
        migrations.AddField(
            model_name="customuser",
            name="totp_last_counter",
            field=models.BigIntegerField(default=-1),
        ),
        migrations.AddField(
            model_name="customuser",
            name="totp_recovery_codes",
            field=models.JSONField(blank=True, default=list),
        ),
    ]
