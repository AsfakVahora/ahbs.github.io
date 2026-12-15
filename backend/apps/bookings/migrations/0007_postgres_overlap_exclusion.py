# Database-level overlap prevention for PostgreSQL using btree_gist.
# On SQLite (local tests), application-level transaction locks + find_conflicts() enforce overlap rules.

from django.db import migrations


def add_pg_exclusion(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    schema_editor.execute('CREATE EXTENSION IF NOT EXISTS btree_gist;')
    schema_editor.execute(
        """
        ALTER TABLE bookings_booking
        ADD CONSTRAINT booking_no_overlapping_active_slot
        EXCLUDE USING gist (
            hall_id WITH =,
            daterange(start_date, end_date, '[]') WITH &&,
            (
                CASE slot
                    WHEN 'morning' THEN int4range(0, 1)
                    WHEN 'evening' THEN int4range(1, 2)
                    ELSE int4range(0, 2)
                END
            ) WITH &&
        )
        WHERE (NOT is_deleted AND status NOT IN ('cancelled', 'rejected'));
        """
    )


def remove_pg_exclusion(apps, schema_editor):
    if schema_editor.connection.vendor != 'postgresql':
        return
    schema_editor.execute(
        'ALTER TABLE bookings_booking DROP CONSTRAINT IF EXISTS booking_no_overlapping_active_slot;'
    )


class Migration(migrations.Migration):

    dependencies = [
        ('bookings', '0006_customer_portal_booking_upgrades'),
    ]

    operations = [
        migrations.RunPython(add_pg_exclusion, remove_pg_exclusion),
    ]
