from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from apps.accounts.models import User

class Command(BaseCommand):
    help='Create the explicit local development demo account. Never runs in production.'
    def handle(self,*args,**kwargs):
        if not settings.DEBUG or not settings.DEMO_LOGIN_ENABLED:
            raise CommandError('Demo accounts require DEBUG=True and DEMO_LOGIN_ENABLED=True.')
        if User.objects.filter(username='admin').exists():
            raise CommandError('The admin username already exists. No credentials were changed.')
        User.objects.create_user(username='admin',password='Demo@123',first_name='Demo Admin',role='owner',language='en')
        self.stdout.write(self.style.SUCCESS('Local development demo account created: admin'))
