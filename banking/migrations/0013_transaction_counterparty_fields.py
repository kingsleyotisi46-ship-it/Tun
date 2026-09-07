from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("banking", "0012_passkey"),
    ]

    operations = [
        migrations.AddField(
            model_name="transaction",
            name="counterparty_account_number",
            field=models.CharField(blank=True, max_length=30),
        ),
        migrations.AddField(
            model_name="transaction",
            name="counterparty_name",
            field=models.CharField(blank=True, max_length=200),
        ),
    ]
