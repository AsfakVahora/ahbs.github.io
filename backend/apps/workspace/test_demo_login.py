import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from apps.accounts.models import User

pytestmark=pytest.mark.django_db

def test_demo_account_is_disabled_in_production():
    with override_settings(DEBUG=False,DEMO_LOGIN_ENABLED=True),pytest.raises(CommandError):
        call_command('create_demo_admin')
    assert not User.objects.filter(username='admin').exists()

def test_demo_account_requires_explicit_opt_in():
    with override_settings(DEBUG=True,DEMO_LOGIN_ENABLED=False),pytest.raises(CommandError):
        call_command('create_demo_admin')

def test_demo_account_signs_in_and_existing_password_is_not_overwritten(client):
    with override_settings(DEBUG=True,DEMO_LOGIN_ENABLED=True):
        call_command('create_demo_admin')
        user=User.objects.get(username='admin')
        assert user.check_password('Demo@123') and user.role=='owner' and not user.is_superuser
        assert client.login(username='admin',password='Demo@123')
        with pytest.raises(CommandError):call_command('create_demo_admin')
        user.refresh_from_db();assert user.check_password('Demo@123')
