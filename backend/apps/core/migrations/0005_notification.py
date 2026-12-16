# Generated safely for Step 1: Notification model.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('bookings', '0006_customer_portal_booking_upgrades'),
        ('core', '0004_businessprofile_upi_id'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name='Notification',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                (
                    'recipient_type',
                    models.CharField(
                        choices=[('admin', 'Admin'), ('customer', 'Customer')],
                        db_index=True,
                        default='admin',
                        max_length=12,
                    ),
                ),
                (
                    'kind',
                    models.CharField(
                        choices=[
                            ('booking_requested', 'New booking request'),
                            ('booking_approved', 'Booking approved'),
                            ('booking_rejected', 'Booking rejected'),
                            ('booking_cancelled', 'Booking cancelled'),
                            ('payment_received', 'Payment received'),
                            ('system', 'System'),
                        ],
                        default='system',
                        max_length=24,
                    ),
                ),
                ('title', models.CharField(max_length=160)),
                ('message', models.TextField(blank=True)),
                ('is_read', models.BooleanField(db_index=True, default=False)),
                ('read_at', models.DateTimeField(blank=True, null=True)),
                (
                    'booking',
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='notifications',
                        to='bookings.booking',
                    ),
                ),
                (
                    'recipient_user',
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='notifications',
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                'ordering': ['-created_at', '-id'],
                'indexes': [
                    models.Index(fields=['recipient_type', 'is_read', 'created_at'], name='core_notifi_recipie_a15f0e_idx'),
                    models.Index(fields=['recipient_user', 'is_read', 'created_at'], name='core_notifi_recipie_82c12c_idx'),
                ],
            },
        ),
    ]
