"""python manage.py backup_db [--keep 30]  -> backups/hallbooking-YYYYMMDD-HHMMSS.json  (run daily from cron)."""
from django.conf import settings
from django.core.management.base import BaseCommand
from apps.core.backup import save_backup_file


class Command(BaseCommand):
    help = "Write a full JSON backup into the backups/ folder and delete old automatic backups."

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=30, help="how many automatic backups to keep (default 30)")

    def handle(self, *args, keep, **opts):
        path = save_backup_file("hallbooking")
        old = sorted(settings.BACKUP_DIR.glob("hallbooking-*.json"))
        for f in old[:-keep] if keep > 0 else []:
            f.unlink()
        self.stdout.write(self.style.SUCCESS(f"Backup saved: {path}"))
