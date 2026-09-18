# Generated migration to encrypt passkey fields

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('banking', '0017_backfill_own_transfer_counterparties'),
    ]

    operations = [
        migrations.AlterField(
            model_name='passkey',
            name='credential_id',
            field=models.BinaryField(unique=True),
        ),
        migrations.AlterField(
            model_name='passkey',
            name='public_key',
            field=models.BinaryField(),
        ),
    ]
