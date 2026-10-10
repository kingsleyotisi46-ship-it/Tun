from datetime import timedelta

from django.db import migrations


def backfill_own_transfer_counterparties(apps, schema_editor):
    Transaction = apps.get_model("banking", "Transaction")

    outgoing = Transaction.objects.select_related("account__user").filter(
        category="transfer",
        amount__lt=0,
        counterparty_name="",
    )
    for transaction in outgoing:
        incoming = (
            Transaction.objects.select_related("account__user")
            .filter(
                category="transfer",
                amount=abs(transaction.amount),
                date__range=(
                    transaction.date - timedelta(minutes=2),
                    transaction.date + timedelta(minutes=2),
                ),
                account__user_id=transaction.account.user_id,
            )
            .exclude(account_id=transaction.account_id)
            .order_by("date")
            .first()
        )
        if not incoming:
            continue

        recipient = incoming.account
        owner_name = (
            f"{recipient.user.first_name} {recipient.user.last_name}".strip() or recipient.user.email
        )
        transaction.counterparty_name = owner_name
        transaction.counterparty_account_name = recipient.name
        transaction.counterparty_account_number = recipient.account_number
        transaction.save(
            update_fields=[
                "counterparty_name",
                "counterparty_account_name",
                "counterparty_account_number",
            ]
        )


class Migration(migrations.Migration):
    dependencies = [
        ("banking", "0016_backfill_transaction_counterparties"),
    ]

    operations = [
        migrations.RunPython(backfill_own_transfer_counterparties, migrations.RunPython.noop),
    ]
