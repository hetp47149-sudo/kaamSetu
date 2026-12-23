import os
import sys

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
sys.path.insert(0, os.path.abspath('backend'))

import django
django.setup()

from django.test.utils import setup_test_environment
setup_test_environment()

from django.test import Client
from django.contrib.auth import get_user_model
from services.models import ServiceCategory
from notifications.models import Notification

User = get_user_model()

def run_tests():
    print("=" * 70)
    print("KAAMSETU — INVALID CATEGORY REMOVAL & NOTIFICATIONS.HTML AUDIT")
    print("=" * 70)

    # TEST 1: Check Database for 'DateTime Audit Trade'
    print("\n[TEST 1] Verifying Database contains NO 'DateTime Audit Trade'...")
    invalid_cats = ServiceCategory.objects.filter(
        name__icontains='DateTime Audit'
    ) | ServiceCategory.objects.filter(slug__icontains='datetime-audit')
    count = invalid_cats.count()
    assert count == 0, f"Found {count} invalid category records: {list(invalid_cats.values())}"
    print("  --> ServiceCategory query returned 0 matches for 'DateTime Audit Trade'.")
    print("  [PASS] Test 1 passed.")

    # TEST 2: Verify Legitimate Service Categories
    print("\n[TEST 2] Verifying Legitimate Service Categories in Database...")
    legitimate_cats = ServiceCategory.objects.filter(is_active=True).order_by('id')
    assert legitimate_cats.exists(), "No active service categories found!"
    cat_names = [c.name for c in legitimate_cats]
    print(f"  --> Found {legitimate_cats.count()} active legitimate categories:")
    for c in legitimate_cats:
        print(f"      - [{c.id}] {c.name} (slug: {c.slug})")
    assert 'Plumbing' in cat_names, "'Plumbing' should exist"
    assert 'Electrical' in cat_names, "'Electrical' should exist"
    assert 'Carpentry' in cat_names, "'Carpentry' should exist"
    print("  [PASS] Test 2 passed.")

    # TEST 3: Verify /book/ Page Rendering and Category Dropdown
    print("\n[TEST 3] Testing /book/ Category Dropdown (Excluding Invalid Category)...")
    client = Client()
    customer = User.objects.filter(role='CUSTOMER').first()
    if not customer:
        customer = User.objects.create(username='audit_cust_user', role='CUSTOMER', phone='9876543210')
    client.force_login(customer)

    resp = client.get('/book/')
    assert resp.status_code == 200, f"GET /book/ failed with status {resp.status_code}"
    content = resp.content.decode('utf-8')

    assert 'DateTime Audit Trade' not in content, "DateTime Audit Trade still appears in /book/ HTML!"
    assert 'datetime-audit-cat' not in content, "datetime-audit-cat slug still appears in /book/ HTML!"
    assert 'Plumbing' in content, "Valid category 'Plumbing' must appear in /book/ HTML"
    assert 'Electrical' in content, "Valid category 'Electrical' must appear in /book/ HTML"
    print("  --> Verified /book/ HTML does NOT contain 'DateTime Audit Trade'.")
    print("  --> Verified /book/ HTML contains legitimate categories.")
    print("  [PASS] Test 3 passed.")

    # TEST 4: Inspect notifications.html Template for Diagnostics
    print("\n[TEST 4] Verifying notifications.html for CSS and JS Syntax...")
    template_path = os.path.join('backend', 'templates', 'customer', 'notifications.html')
    with open(template_path, 'r', encoding='utf-8') as f:
        notif_template = f.read()

    # Verify no template conditionals inside style="" attributes
    assert 'style="padding: 1rem 1.25rem; display: flex;' not in notif_template, "Inline style with template conditional found in notifications.html"
    assert 'background: {% if' not in notif_template, "Template conditional found inside CSS background property"
    assert '{% if not n.is_read %}background:' not in notif_template, "Template conditional found inside inline CSS style"
    assert 'onclick="markNotificationRead({{ n.id }})"' not in notif_template, "Template variable interpolation found inside JS onclick handler"
    assert 'data-id="{{ n.id }}"' in notif_template, "Expected data-id attribute on mark-as-read button"
    assert 'onclick="markNotificationRead(this.dataset.id)"' in notif_template, "Expected clean JS invocation using this.dataset.id"
    assert '.dash-notif-item' in notif_template, "Expected .dash-notif-item CSS class definition"
    assert '.dash-notif-item.is-unread' in notif_template, "Expected .dash-notif-item.is-unread CSS class definition"
    print("  --> Verified zero template conditionals inside inline style attributes.")
    print("  --> Verified clean JS onclick with data-id attribute.")
    print("  --> Verified scoped CSS classes defined properly.")
    print("  [PASS] Test 4 passed.")

    # TEST 5: Verify GET /customer/notifications/ Renders Correctly
    print("\n[TEST 5] Testing GET /customer/notifications/ Response & Markup...")
    # Create sample notification if none exist
    notif = Notification.objects.filter(user=customer).first()
    if not notif:
        notif = Notification.objects.create(
            user=customer,
            notification_type='booking',
            title='Audit Service Scheduled',
            message='Your audit technician is scheduled.',
            is_read=False
        )

    notif_resp = client.get('/customer/notifications/')
    assert notif_resp.status_code == 200, f"GET /customer/notifications/ failed with status {notif_resp.status_code}"
    notif_html = notif_resp.content.decode('utf-8')

    assert 'dash-notif-item' in notif_html, "Rendered HTML must contain .dash-notif-item"
    assert 'markNotificationRead(this.dataset.id)' in notif_html, "Rendered HTML must contain safe JS handler"
    assert f'data-id="{notif.id}"' in notif_html, f"Rendered HTML must contain data-id='{notif.id}'"
    print(f"  --> notifications.html rendered 200 OK with valid markup for notification #{notif.id}.")
    print("  [PASS] Test 5 passed.")

    print("\n" + "=" * 70)
    print("ALL 5 AUDIT & VERIFICATION TESTS PASSED SUCCESSFULLY 100%!")
    print("=" * 70)

if __name__ == '__main__':
    run_tests()
