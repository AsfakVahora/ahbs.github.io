# Generated safely to allow image and PDF receipt uploads in Expense.bill.

import apps.expenses.models
import django.core.validators
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("expenses", "0002_default_categories"),
    ]

    operations = [
        migrations.AlterField(
            model_name="expense",
            name="bill",
            field=models.FileField(
                blank=True,
                upload_to="bills/%Y/%m/",
                validators=[
                    django.core.validators.FileExtensionValidator(["jpg", "jpeg", "png", "webp", "pdf"]),
                    apps.expenses.models.validate_bill,
                ],
                verbose_name="Bill photo",
            ),
        ),
    ]
