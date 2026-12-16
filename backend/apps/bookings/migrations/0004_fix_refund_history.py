from django.db import migrations


def fix(apps, schema_editor):
    Log, Payment = apps.get_model("bookings", "BookingLog"), apps.get_model("payments", "Payment")
    refunds = set(Payment.objects.filter(kind="refund").values_list("receipt_no", flat=True))
    for log in Log.objects.filter(action="payment"):
        no = (log.details or "").split(" ")[0]
        if no in refunds:
            amount = log.details.split(" ", 1)[1] if " " in log.details else ""
            log.action = "refund"
            log.details = f"{no} -{amount}" if amount and not amount.startswith("-") else log.details
            log.save(update_fields=["action", "details"])


class Migration(migrations.Migration):
    dependencies = [("bookings", "0003_booking_discount_percent_alter_bookinglog_action"), ("payments", "0001_initial")]
    operations = [migrations.RunPython(fix, migrations.RunPython.noop)]
