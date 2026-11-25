from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [
        ("banking", "0018_encrypt_passkey_fields"),
    ]

    operations = [
        migrations.AlterField(
            model_name="bankaccount",
            name="account_number",
            field=models.CharField(max_length=25, unique=True),
        ),
        migrations.AddConstraint(
            model_name="customuser",
            constraint=models.UniqueConstraint(
                fields=("account_number",),
                condition=~Q(account_number=""),
                name="banking_unique_nonempty_customer_account_number",
            ),
        ),
    ]
