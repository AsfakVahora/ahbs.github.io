"""The shared shell must preserve role access and navigation destinations."""
import pytest
from django.urls import reverse
from apps.accounts.models import User

pytestmark = pytest.mark.django_db

@pytest.mark.parametrize('role', ['owner', 'manager', 'staff'])
def test_navigation_preserves_role_destinations(client, role):
    user = User.objects.create_user(username=role, role=role, language='en')
    client.force_login(user)
    response = client.get(reverse('dashboard'))
    assert response.status_code == 200
    html = response.content.decode()
    assert 'id="admin-menu"' in html
    assert 'aria-haspopup="dialog"' in html
    assert 'admin-navigation.js' in html and 'admin-ozylix.css' in html
    for name in ['dashboard', 'calendar', 'booking_list', 'booking_new', 'notifications', 'set_pin', 'password_change', 'logout']:
        assert f'"{reverse(name)}"' in html
    for name in ['expense_list', 'reports', 'hall_list']:
        assert (f'href="{reverse(name)}"' in html) == (role in ['manager', 'owner'])
    for name in ['user_list', 'backup', 'settings']:
        assert (f'href="{reverse(name)}"' in html) == (role == 'owner')
    assert 'csrfmiddlewaretoken' in html


def test_logged_out_page_does_not_show_admin_menu(client):
    response = client.get(reverse('login'))
    assert response.status_code == 200
    assert b'id="admin-menu"' not in response.content
