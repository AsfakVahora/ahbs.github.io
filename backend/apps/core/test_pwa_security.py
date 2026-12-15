import json
import pytest
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from apps.accounts.models import User
from apps.expenses.models import Expense, ExpenseCategory
from apps.halls.models import Hall

pytestmark = pytest.mark.django_db
PNG = (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?"
       b"\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82")


def user(role): return User.objects.create_user(username=role, password="x", role=role, language="en")


# ---------- PWA ----------
def test_manifest_is_valid_and_icons_exist(client):
    r = client.get("/manifest.webmanifest")
    assert r.status_code == 200 and r["Content-Type"].startswith("application/manifest+json")
    m = json.loads(r.content)
    assert m["display"] == "standalone" and m["start_url"] == "/" and m["theme_color"] == "#f4f1e8"
    sizes = {i["sizes"] for i in m["icons"]}
    assert {"192x192", "512x512"} <= sizes and any(i["purpose"] == "maskable" for i in m["icons"])
    from django.conf import settings
    for i in m["icons"]:
        assert (settings.BASE_DIR / "static" / "icons" / i["src"].rsplit("/", 1)[-1]).exists(), i["src"]

def test_service_worker_never_caches_pages(client):
    r = client.get("/sw.js")
    js = r.content.decode()
    assert r.status_code == 200 and "javascript" in r["Content-Type"] and r["Cache-Control"] == "no-cache"
    assert '"navigate"' in js and "caches.match(OFFLINE)" in js and "/offline/" in js
    assert 'req.method !== "GET"' in js and "/api/" not in js            # API / POST never touched

def test_offline_page_and_health_are_public(client):
    assert client.get("/offline/").status_code == 200
    r = client.get("/healthz")
    assert r.status_code == 200 and r.json() == {"status": "ok"}

def test_pages_link_manifest_icons_and_register_worker(client):
    html = client.get("/accounts/login/").content.decode()
    assert 'rel="manifest"' in html and "apple-touch-icon" in html and "serviceWorker" in html
    client.force_login(user("owner"))
    assert "pwa-install" in client.get("/").content.decode()

def test_pwa_urls_work_even_when_pin_locked(client):
    u = user("manager"); u.set_pin("1234"); client.force_login(u)
    s = client.session; s["pin_unlocked"] = False; s.save()
    for url in ("/sw.js", "/manifest.webmanifest", "/offline/", "/healthz"):
        assert client.get(url).status_code == 200, url
    assert client.get("/").status_code == 302

# ---------- protected media ----------
@pytest.fixture
def files(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    cat = ExpenseCategory.objects.first()
    e = Expense.objects.create(category=cat, amount=10)
    e.bill.save("bill1.png", ContentFile(PNG), save=True)
    h = Hall.objects.create(name="H"); h.photo.save("hall1.png", ContentFile(PNG), save=True)
    return e, h

def test_media_requires_login(client, files):
    e, h = files
    assert client.get("/" + e.bill.url.lstrip("/")).status_code == 302
    assert client.get("/" + h.photo.url.lstrip("/")).status_code == 302

def test_bill_photos_are_manager_only_but_hall_photos_for_all(client, files):
    e, h = files
    client.force_login(user("staff"))
    assert client.get("/" + e.bill.url.lstrip("/")).status_code == 403
    assert client.get("/" + h.photo.url.lstrip("/")).status_code == 200
    client.force_login(user("manager"))
    r = client.get("/" + e.bill.url.lstrip("/"))
    assert r.status_code == 200 and r["Cache-Control"].startswith("private") and b"".join(r.streaming_content).startswith(b"\x89PNG")

def test_media_path_traversal_blocked(client, files, settings, tmp_path):
    (tmp_path.parent / "secret.txt").write_text("top secret")
    client.force_login(user("owner"))
    for bad in ("/media/../secret.txt", "/media/%2e%2e/secret.txt", "/media/bills/../../secret.txt"):
        assert client.get(bad).status_code in (301, 302, 400, 404), bad
        assert b"top secret" not in client.get(bad).content

def test_bill_upload_over_5mb_rejected(client):
    client.force_login(user("manager"))
    cat = ExpenseCategory.objects.first()
    big = SimpleUploadedFile("big.png", PNG + b"0" * (5 * 1024 * 1024 + 10), content_type="image/png")
    r = client.post("/expenses/new/", {"date": "2026-12-01", "category": cat.id, "amount": "5", "mode": "cash", "bill": big})
    assert r.status_code == 200 and Expense.objects.count() == 0
