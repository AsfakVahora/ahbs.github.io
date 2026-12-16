# Create shared database cache table for multi-worker rate limiting in production.

from django.core.management import call_command
from django.db import migrations


def create_cache_table(apps, schema_editor):
    call_command("createcachetable", "ahbs_cache", database=schema_editor.connection.alias, verbosity=0)


def drop_cache_table(apps, schema_editor):
    if "ahbs_cache" in schema_editor.connection.introspection.table_names():
        schema_editor.execute(f'DROP TABLE {schema_editor.quote_name("ahbs_cache")};')


class Migration(migrations.Migration):

    dependencies = [
        ("core", "0005_notification"),
    ]

    operations = [
        migrations.RunPython(create_cache_table, drop_cache_table),
    ]
