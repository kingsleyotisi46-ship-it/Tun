from django.db import migrations


def replace_demo_account_numbers(apps, schema_editor):
    BankAccount = apps.get_model("banking", "BankAccount")
    replacements = {
        "1234-5678-9012-4521": "847291630514",
        "1234-5678-9012-7832": "593817204668",
        "1234-5678-9012-9012": "716405938271",
    }
    for previous, replacement in replacements.items():
        BankAccount.objects.filter(account_number=previous).update(account_number=replacement)


class Migration(migrations.Migration):
    dependencies = [
        ("banking", "0013_transaction_counterparty_fields"),
    ]

    operations = [
        migrations.RunPython(replace_demo_account_numbers, migrations.RunPython.noop),
    ]
