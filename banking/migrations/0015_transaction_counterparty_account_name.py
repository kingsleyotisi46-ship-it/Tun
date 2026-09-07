from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("banking", "0014_replace_demo_account_numbers"),
    ]

    operations = [
        migrations.AddField(
            model_name="transaction",
            name="counterparty_account_name",
            field=models.CharField(blank=True, max_length=100),
        ),
    ]
