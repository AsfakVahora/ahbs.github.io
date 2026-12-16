# Generated safely for Step 1: add customer role and email_verified on User.

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('accounts', '0002_user_access_rules_user_access_version'),
    ]

    operations = [
        migrations.AddField(
            model_name='user',
            name='email_verified',
            field=models.BooleanField(default=False, verbose_name='Email verified'),
        ),
        migrations.AlterField(
            model_name='user',
            name='role',
            field=models.CharField(
                choices=[
                    ('owner', 'Owner'),
                    ('manager', 'Manager'),
                    ('staff', 'Staff'),
                    ('customer', 'Customer'),
                ],
                default='staff',
                max_length=10,
            ),
        ),
    ]
