import pytest

from apps.accounts.models import User
from apps.bookings.models import Customer

pytestmark = pytest.mark.django_db


def make_customer(username="profile-customer", mobile="9876500001"):
    user = User.objects.create_user(
        username=username,
        password="Strong!Pass99",
        first_name="Asha Patel",
        mobile=mobile,
        email=f"{username}@example.com",
        role=User.Role.CUSTOMER,
        language="en",
    )
    customer = Customer.objects.create(
        user=user,
        name="Asha Patel",
        mobile=mobile,
        email=user.email,
        address="Old address",
        language="en",
    )
    return user, customer


def test_customer_can_view_and_update_profile(client):
    user, customer = make_customer()
    client.force_login(user)

    response = client.get("/accounts/profile/")
    assert response.status_code == 200
    assert "My Profile" in response.content.decode()
    assert "Old address" in response.content.decode()
    assert "/accounts/profile/" in response.content.decode()

    response = client.post(
        "/accounts/profile/",
        {
            "full_name": "Asha Vahora",
            "mobile": "9876500002",
            "email": "asha.vahora@example.com",
            "address": "New Anand address",
            "language": "gu",
        },
    )
    assert response.status_code == 302 and response.url == "/accounts/profile/"
    user.refresh_from_db()
    customer.refresh_from_db()
    assert user.first_name == "Asha Vahora"
    assert user.mobile == "9876500002"
    assert user.email == "asha.vahora@example.com"
    assert user.language == "gu"
    assert customer.name == "Asha Vahora"
    assert customer.mobile == "9876500002"
    assert customer.email == "asha.vahora@example.com"
    assert customer.address == "New Anand address"
    assert customer.language == "gu"


def test_customer_profile_rejects_duplicate_contacts_and_staff_cannot_access(client):
    user, customer = make_customer()
    other, _ = make_customer(username="other-customer", mobile="9876500003")
    client.force_login(user)

    response = client.post(
        "/accounts/profile/",
        {
            "full_name": "Asha Patel",
            "mobile": other.mobile,
            "email": customer.email,
            "address": "No change",
            "language": "en",
        },
    )
    assert response.status_code == 200
    assert "already linked to another account" in response.content.decode()
    user.refresh_from_db()
    assert user.mobile == "9876500001"

    staff = User.objects.create_user(username="profile-staff", password="Strong!Pass99", role=User.Role.STAFF)
    client.force_login(staff)
    assert client.get("/accounts/profile/").status_code == 403
