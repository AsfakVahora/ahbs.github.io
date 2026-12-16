# Generated safely for Step 1: Customer link/email, Booking workflow fields + backfill, BlockedDate, BookingLog actions.

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


def backfill_booking_codes(apps, schema_editor):
    Booking = apps.get_model('bookings', 'Booking')
    counters = {}
    for booking in Booking._base_manager.order_by('id'):
        if booking.booking_code:
            continue
        year = booking.start_date.year if booking.start_date else 2026
        seq = counters.get(year, 0) + 1
        counters[year] = seq
        booking.booking_code = f"AHBS-{year}-{seq:04d}"
        booking.save(update_fields=['booking_code'])


class Migration(migrations.Migration):

    dependencies = [
        ('bookings', '0005_booking_bookings_bo_status_aeddf5_idx'),
        ('halls', '0002_hall_description_hall_facilities_hall_hall_type_and_more'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name='customer',
            name='email',
            field=models.EmailField(blank=True, default='', max_length=254, verbose_name='Email'),
        ),
        migrations.AddField(
            model_name='customer',
            name='user',
            field=models.OneToOneField(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='customer_profile',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='booking',
            name='additional_requirements',
            field=models.TextField(blank=True, default='', verbose_name='Additional requirements'),
        ),
        migrations.AddField(
            model_name='booking',
            name='booking_code',
            field=models.CharField(blank=True, editable=False, max_length=24, null=True, verbose_name='Booking ID'),
        ),
        migrations.AddField(
            model_name='booking',
            name='rejection_reason',
            field=models.CharField(blank=True, default='', max_length=500, verbose_name='Rejection reason'),
        ),
        migrations.AddField(
            model_name='booking',
            name='reviewed_at',
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name='booking',
            name='reviewed_by',
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='reviewed_bookings',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name='booking',
            name='source',
            field=models.CharField(
                choices=[('admin', 'Admin'), ('customer', 'Customer portal')],
                db_index=True,
                default='admin',
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name='booking',
            name='submitted_email',
            field=models.EmailField(blank=True, default='', max_length=254, verbose_name='Customer email'),
        ),
        migrations.AlterField(
            model_name='booking',
            name='status',
            field=models.CharField(
                choices=[
                    ('pending', 'Pending approval'),
                    ('tentative', 'Tentative'),
                    ('confirmed', 'Confirmed'),
                    ('completed', 'Completed'),
                    ('cancelled', 'Cancelled'),
                    ('rejected', 'Rejected'),
                ],
                db_index=True,
                default='confirmed',
                max_length=12,
            ),
        ),
        migrations.RunPython(backfill_booking_codes, migrations.RunPython.noop),
        migrations.AlterField(
            model_name='booking',
            name='booking_code',
            field=models.CharField(editable=False, max_length=24, unique=True, verbose_name='Booking ID'),
        ),
        migrations.AlterField(
            model_name='bookinglog',
            name='action',
            field=models.CharField(
                choices=[
                    ('requested', 'Booking requested'),
                    ('approved', 'Booking approved'),
                    ('rejected', 'Booking rejected'),
                    ('created', 'Booking created'),
                    ('updated', 'Booking edited'),
                    ('cancelled', 'Booking cancelled'),
                    ('deleted', 'Booking deleted'),
                    ('payment', 'Payment added'),
                    ('refund', 'Refund given'),
                    ('payment_deleted', 'Payment removed'),
                ],
                max_length=20,
            ),
        ),
        migrations.CreateModel(
            name='BlockedDate',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name='ID')),
                ('created_at', models.DateTimeField(auto_now_add=True)),
                ('updated_at', models.DateTimeField(auto_now=True)),
                ('start_date', models.DateField(db_index=True, verbose_name='Start date')),
                ('end_date', models.DateField(db_index=True, verbose_name='End date')),
                (
                    'slot',
                    models.CharField(
                        choices=[('morning', 'Morning'), ('evening', 'Evening'), ('full', 'Full day')],
                        default='full',
                        max_length=8,
                        verbose_name='Time slot',
                    ),
                ),
                ('reason', models.CharField(blank=True, max_length=200, verbose_name='Reason')),
                (
                    'created_by',
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name='+',
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    'hall',
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name='blocked_dates',
                        to='halls.hall',
                    ),
                ),
            ],
            options={
                'ordering': ['start_date', 'id'],
                'indexes': [models.Index(fields=['hall', 'start_date', 'end_date'], name='bookings_bl_hall_id_0f6a6c_idx')],
                'constraints': [
                    models.CheckConstraint(
                        condition=models.Q(('end_date__gte', models.F('start_date'))),
                        name='blocked_date_end_after_start',
                    )
                ],
            },
        ),
    ]
