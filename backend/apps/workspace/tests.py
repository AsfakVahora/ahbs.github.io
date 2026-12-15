import datetime as dt
import io
from decimal import Decimal
import pytest
from django.contrib.sessions.models import Session
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient
from apps.accounts.models import User
from apps.bookings.models import Booking, Customer
from apps.expenses.models import Expense, ExpenseCategory
from apps.halls.models import Hall
from apps.payments.models import Payment
from .models import SocialPost, AdminAudit

pytestmark=pytest.mark.django_db

def make_user(role='owner',name=None,**kwargs):return User.objects.create_user(username=name or role,password='SecureTest987!',role=role,language='en',**kwargs)

def booking():
    h=Hall.objects.create(name='Test Hall',capacity=200)
    c=Customer.objects.create(name='Test guest',mobile='9876543210')
    today=timezone.localdate()
    return Booking.objects.create(customer=c,hall=h,start_date=today,end_date=today,slot='full',total_rent=10000)

@pytest.mark.parametrize('path',['/social/','/social/new/','/insights/','/team/','/audit/','/social/connections/'])
def test_new_pages_require_sign_in(client,path):assert client.get(path).status_code==302

@pytest.mark.parametrize('path',['/team/','/audit/','/social/connections/'])
def test_owner_only_screens(client,path):
    client.force_login(make_user('manager'));assert client.get(path).status_code==403

def test_staff_social_can_be_delegated_without_approval(client):
    u=make_user('staff');client.force_login(u)
    assert client.get('/social/').status_code==403
    u.access_rules={'social':True};u.save()
    assert client.get('/social/').status_code==200
    p=SocialPost.objects.create(title='Test',kind='text',platforms=['facebook'],status='review',scheduled_at=timezone.now()+dt.timedelta(days=1))
    assert client.post(reverse('social_action',args=[p.pk]),{'action':'approve'}).status_code==403

def test_revoked_capability_blocks_browser_and_jwt(client):
    u=make_user('staff',access_rules={'bookings_create':False})
    client.force_login(u)
    assert client.get('/bookings/new/').status_code==403
    api=APIClient();token=api.post('/api/v1/auth/token/',{'username':u.username,'password':'SecureTest987!'}).json()['access']
    api.credentials(HTTP_AUTHORIZATION='Bearer '+token)
    assert api.post('/api/v1/bookings/',{},format='json').status_code==403

def test_payment_revocation_blocks_booking_advance(client):
    u=make_user('staff',access_rules={'payments':False});client.force_login(u)
    assert client.post('/bookings/new/',{'advance':'50'}).status_code==403

def test_cancel_restriction_applies_to_api_patch():
    b=booking();u=make_user('manager',access_rules={'bookings_cancel':False});api=APIClient();api.force_authenticate(u)
    assert api.patch(f'/api/v1/bookings/{b.pk}/',{'status':'cancelled'},format='json').status_code==400
    b.refresh_from_db();assert b.status=='confirmed'

def test_revoke_invalidates_sessions_and_refresh_tokens(client):
    owner=make_user();staff=make_user('staff')
    api=APIClient();tokens=api.post('/api/v1/auth/token/',{'username':'staff','password':'SecureTest987!'}).json()
    other=type(client)();other.force_login(staff)
    client.force_login(owner)
    assert client.post(reverse('team_action',args=[staff.pk]),{'action':'revoke'}).status_code==302
    staff.refresh_from_db();assert not staff.is_active and staff.access_version==1
    assert other.get('/').status_code==302
    api.credentials(HTTP_AUTHORIZATION='Bearer '+tokens['access']);assert api.get('/api/v1/auth/me/').status_code==401
    client.post(reverse('team_action',args=[staff.pk]),{'action':'restore'})
    api.credentials();assert api.post('/api/v1/auth/token/refresh/',{'refresh':tokens['refresh']}).status_code==401
    assert AdminAudit.objects.filter(action='Staff access revoked').exists()

def test_owner_cannot_revoke_self(client):
    owner=make_user();client.force_login(owner);client.post(reverse('team_action',args=[owner.pk]),{'action':'revoke'})
    owner.refresh_from_db();assert owner.is_active

def test_permissions_cannot_raise_staff_role_ceiling(client):
    owner=make_user();staff=make_user('staff');client.force_login(owner)
    client.post(reverse('team_action',args=[staff.pk]),{'action':'permissions','permissions':['expenses','reports','social','bookings_view']})
    staff.refresh_from_db();assert not staff.can_access('reports') and not staff.can_access('expenses') and staff.can_access('social')

def test_draft_save_and_invalid_media(client):
    client.force_login(make_user())
    r=client.post('/social/new/',{'title':'Update','kind':'text','platforms':['facebook'],'caption':'Hello','intent':'draft'})
    assert r.status_code==302 and SocialPost.objects.get().status=='draft'
    bad=SimpleUploadedFile('photo.png',b'<script>bad</script>',content_type='image/png')
    r=client.post('/social/new/',{'title':'Bad','kind':'image','platforms':['instagram'],'asset':bad})
    assert r.status_code==200 and b'valid JPG' in r.content and SocialPost.objects.count()==1

def test_review_requires_media_and_future_date(client):
    client.force_login(make_user())
    r=client.post('/social/new/',{'title':'Missing','kind':'image','platforms':['instagram'],'intent':'review','scheduled_at':(timezone.localtime()+dt.timedelta(days=1)).strftime('%Y-%m-%dT%H:%M')})
    assert r.status_code==200 and SocialPost.objects.count()==0

def test_schedule_and_blocked_worker_never_publishes(client):
    owner=make_user();client.force_login(owner)
    p=SocialPost.objects.create(title='Venue news',kind='text',platforms=['facebook'],status='review',scheduled_at=timezone.now()+dt.timedelta(days=1))
    client.post(reverse('social_action',args=[p.pk]),{'action':'approve'});p.refresh_from_db();assert p.status=='scheduled' and p.approved_by==owner
    SocialPost.objects.filter(pk=p.pk).update(scheduled_at=timezone.now()-dt.timedelta(minutes=1))
    call_command('process_social_queue',stdout=io.StringIO());p.refresh_from_db()
    assert p.status=='blocked' and p.published_at is None and not p.published_url

def test_manual_publication_is_per_platform(client):
    client.force_login(make_user())
    p=SocialPost.objects.create(title='Test',kind='text',platforms=['facebook','whatsapp'],status='scheduled')
    url=reverse('social_action',args=[p.pk])
    client.post(url,{'action':'manual','platform':'facebook','published_url':'https://evil.com/post'})
    p.refresh_from_db();assert not p.manual_urls
    client.post(url,{'action':'manual','platform':'facebook','published_url':'https://www.facebook.com/test/posts/123'})
    p.refresh_from_db();assert p.status=='scheduled' and p.manual_urls['facebook']
    client.post(url,{'action':'manual','platform':'whatsapp','published_url':'https://www.whatsapp.com/channel/test'})
    p.refresh_from_db();assert p.status=='published' and p.published_at

def test_analytics_totals_and_distinct_occupancy(client):
    b=booking();Payment.objects.create(booking=b,amount=3000,date=timezone.localdate())
    cat=ExpenseCategory.objects.first() or ExpenseCategory.objects.create(name='Power')
    Expense.objects.create(category=cat,amount=500,date=timezone.localdate())
    client.force_login(make_user())
    data=client.get('/workspace/metrics/?months=3').json()
    assert data['net_income']==3000 and data['spend']==500 and data['profit']==2500 and data['pending']==7000
    assert data['occupancy']==3 and data['hall_occupancy'][0]['value']==3

def test_staff_analytics_contains_no_financial_payload(client):
    booking();client.force_login(make_user('staff'))
    data=client.get('/workspace/metrics/').json()
    assert not data['show_finance'] and 'income' not in data and 'collection_queue' not in data

def test_admin_html_escapes_social_caption(client):
    client.force_login(make_user());SocialPost.objects.create(title='<script>alert(1)</script>',caption='<img onerror=bad>',kind='text',platforms=['facebook'])
    r=client.get('/social/');assert b'<script>alert(1)</script>' not in r.content and b'&lt;script&gt;' in r.content

@pytest.mark.parametrize('path',['/social/','/social/new/','/insights/','/team/','/audit/','/social/connections/','/settings/'])
def test_owner_pages_render(client,path):
    client.force_login(make_user());assert client.get(path).status_code==200


def test_workspace_backup_roundtrip_keeps_social_records(client):
    from apps.core import backup
    owner=make_user();p=SocialPost.objects.create(title='Backup post',kind='text',platforms=['facebook'],created_by=owner)
    audit=AdminAudit.objects.create(actor=owner,action='Staff example',subject='test')
    payload=backup.make_backup();backup.restore_backup(payload)
    assert SocialPost.objects.get(pk=p.pk).title=='Backup post'
    assert AdminAudit.objects.get(pk=audit.pk).actor==owner
