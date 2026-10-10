from django.db import migrations


def backfill_transaction_counterparties(apps, schema_editor):
    Transaction = apps.get_model("banking", "Transaction")
    Transfer = apps.get_model("banking", "Transfer")
    BankAccount = apps.get_model("banking", "BankAccount")

    transfers = list(Transfer.objects.select_related("from_account__user").all())
    for transaction in Transaction.objects.select_related("account__user").filter(
        category="transfer",
        counterparty_name="",
    ):
        candidates = []
        if transaction.amount < 0:
            candidates = [
                transfer
                for transfer in transfers
                if transfer.from_account_id == transaction.account_id
                and transfer.amount == abs(transaction.amount)
            ]
            if candidates:
                transfer = min(candidates, key=lambda item: abs(item.date - transaction.date))
                transaction.counterparty_name = transfer.to_name
                transaction.counterparty_account_number = transfer.to_account_number
                recipient_account = BankAccount.objects.filter(
                    account_number=transfer.to_account_number
                ).first()
                transaction.counterparty_account_name = (
                    recipient_account.name if recipient_account else transfer.to_name
                )
        else:
            account_number = transaction.account.account_number
            candidates = [
                transfer
                for transfer in transfers
                if transfer.to_bank == "Offshore FinTech"
                and transfer.to_account_number == account_number
                and transfer.amount == transaction.amount
            ]
            if candidates:
                transfer = min(candidates, key=lambda item: abs(item.date - transaction.date))
                sender = transfer.from_account
                transaction.counterparty_name = (
                    f"{sender.user.first_name} {sender.user.last_name}".strip() or sender.user.email
                )
                transaction.counterparty_account_number = sender.account_number
                transaction.counterparty_account_name = sender.name

        if transaction.counterparty_name:
            transaction.save(
                update_fields=[
                    "counterparty_name",
                    "counterparty_account_name",
                    "counterparty_account_number",
                ]
            )


class Migration(migrations.Migration):
    dependencies = [
        ("banking", "0015_transaction_counterparty_account_name"),
    ]

    operations = [
        migrations.RunPython(backfill_transaction_counterparties, migrations.RunPython.noop),
    ]
