from django.db import migrations

DEFAULTS = [
    ("Electricity", "बिजली", "વીજળી"), ("Salary", "वेतन", "પગાર"), ("Cleaning", "सफाई", "સફાઈ"),
    ("Decoration", "सजावट", "સજાવટ"), ("Repair", "मरम्मत", "સમારકામ"),
    ("Maintenance", "रखरखाव", "જાળવણી"), ("Other", "अन्य", "અન્ય"),
]


def add_defaults(apps, schema_editor):
    Cat = apps.get_model("expenses", "ExpenseCategory")
    for name, hi, gu in DEFAULTS:
        Cat.objects.get_or_create(name=name, defaults={"name_hi": hi, "name_gu": gu})


class Migration(migrations.Migration):
    dependencies = [("expenses", "0001_initial")]
    operations = [migrations.RunPython(add_defaults, migrations.RunPython.noop)]
