"""No API credentials exist yet: due posts are truthfully marked blocked, never published."""
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from apps.workspace.models import SocialPost

class Command(BaseCommand):
    help='Mark due scheduled posts as needing API connection. Does not publish externally.'
    def handle(self,*args,**options):
        with transaction.atomic():
            posts=SocialPost.objects.select_for_update().filter(status='scheduled',scheduled_at__lte=timezone.now())
            n=posts.update(status='blocked',last_error='No approved API connection. Publish manually or finish platform integration.',updated_at=timezone.now())
        self.stdout.write(f'{n} due posts marked needs connection. No external posts were sent.')
