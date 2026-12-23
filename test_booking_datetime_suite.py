import os
import sys
from datetime import timedelta
from decimal import Decimal

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
sys.path.insert(0, os.path.abspath('backend'))

import django
django.setup()

from django.test.utils import setup_test_environment
setup_test_environment()

from django.conf import settings
from django.utils import timezone
from django.test import Client
from django.contrib.auth import get_user_model

from bookings.models import Booking
from services.models import ServiceCategory
from tracking.models import TrackingSession

User = get_user_model()


def run_datetime_and_css_tests():
    print("=" * 70)
    print("KAAMSETU — BOOKING SYSTEM DATE/TIME & TRACK.HTML CSS AUDIT SUITE")
    print("=" * 70)

    # 1. Timezone Configuration Audit
    print("\n[TEST 1] Verifying Timezone & Django Settings...")
    assert settings.TIME_ZONE == 'Asia/Kolkata', f"Expected TIME_ZONE='Asia/Kolkata', got {settings.TIME_ZONE}"
    assert settings.USE_TZ is True, f"Expected USE_TZ=True, got {settings.USE_TZ}"
    now_local = timezone.localtime(timezone.now())
    print(f"  --> Active Timezone: {settings.TIME_ZONE} | USE_TZ: {settings.USE_TZ}")
    print(f"  --> Authoritative Local Datetime: {now_local.strftime('%Y-%m-%d %H:%M:%S %Z')}")
    print("  [PASS] Test 1 passed.")

    # 2. Inspect track.html for CSS Errors and Inline Template Expressions
    print("\n[TEST 2] Verifying track.html CSS Block and Syntax...")
    track_path = os.path.join('backend', 'templates', 'customer', 'track.html')
    with open(track_path, 'r', encoding='utf-8') as f:
        track_content = f.read()

    # Verify no template expressions inside style="" attributes
    assert 'color: {% if' not in track_content, "CSS error: Template conditional found inside style attribute"
    assert '.telemetry-status-live' in track_content, "CSS class .telemetry-status-live must be defined in <style>"
    assert '.telemetry-status-pending' in track_content, "CSS class .telemetry-status-pending must be defined in <style>"
    assert 'class="dash-kpi-value {% if tracking.last_latitude %}telemetry-status-live' in track_content, "Class binding must be used instead of inline CSS interpolation"
    assert '#google-tracking-map' in track_content, "Map container ID must be present"
    print("  --> Verified track.html has zero template conditionals inside inline style declarations.")
    print("  --> Verified .telemetry-status-live and .telemetry-status-pending classes are properly defined.")
    print("  [PASS] Test 2 passed.")

    # 3. Setup Test User & Client
    print("\n[TEST 3] Initializing Test User & Category Fixtures...")
    client = Client()
    customer, _ = User.objects.get_or_create(
        phone='9898000088',
        defaults={'username': 'dt_test_cust', 'role': 'CUSTOMER', 'first_name': 'Devan'}
    )
    client.force_login(customer)

    category = ServiceCategory.objects.filter(is_active=True).exclude(slug__icontains='test').first()
    if not category:
        category = ServiceCategory.objects.first()
    print("  --> Fixtures initialized: Customer ID:", customer.id, "| Category:", category.name)
    print("  [PASS] Test 3 passed.")

    # 4. Verify book_service GET request renders current system date and time
    print("\n[TEST 4] Testing GET /book/ (Verifying Dynamic Current Date & Time Defaults)...")
    get_resp = client.get('/book/')
    assert get_resp.status_code == 200, f"Expected 200, got {get_resp.status_code}"
    
    expected_today = now_local.date().strftime('%Y-%m-%d')
    html = get_resp.content.decode('utf-8')
    assert f'value="{expected_today}"' in html, f"Input must have value={expected_today}"
    assert f'min="{expected_today}"' in html, f"Input must have min={expected_today}"

    context_default_time = None
    if get_resp.context:
        context_default_date = get_resp.context.get('default_date')
        context_default_time = get_resp.context.get('default_time')
        context_min_date = get_resp.context.get('min_date')
        assert context_default_date == expected_today, f"Expected {expected_today}, got {context_default_date}"
        assert context_min_date == expected_today, f"Expected min_date={expected_today}, got {context_min_date}"
        print(f"  --> Context default_date: {context_default_date} (Authoritative IST Date)")
        print(f"  --> Context default_time: {context_default_time} (Authoritative IST Time)")
        print(f"  --> Context min_date: {context_min_date}")
    else:
        context_default_time = now_local.strftime('%H:%M')
        print(f"  --> Rendered HTML confirmed value={expected_today} and min={expected_today}")
    print("  [PASS] Test 4 passed.")

    # 5. Backend Validation: Past Date Rejection
    print("\n[TEST 5] Testing Backend Validation for Past Date Rejection...")
    past_date_str = (now_local.date() - timedelta(days=5)).strftime('%Y-%m-%d')
    past_post = client.post('/book/', {
        'category': category.id,
        'issue_description': 'Past date test description',
        'address': 'Ellisbridge, Ahmedabad',
        'preferred_date': past_date_str,
        'preferred_time_start': '10:00',
    })
    # Should re-render form with error message, not redirect to booking detail
    assert past_post.status_code == 200, f"Expected 200 (re-render form), got {past_post.status_code}"
    past_booking_exists = Booking.objects.filter(customer=customer, preferred_date=past_date_str).exists()
    assert not past_booking_exists, "Booking with past date must NOT be created!"
    print("  --> Past date submission correctly rejected by backend validation.")
    print("  [PASS] Test 5 passed.")

    # 6. Backend Validation: Today's Date Booking Creation
    print("\n[TEST 6] Testing Booking Creation for Today with Dynamic Date & Time...")
    today_post = client.post('/book/', {
        'category': category.id,
        'issue_description': 'Today booking test description',
        'address': 'Paldi, Ahmedabad, Gujarat',
        'preferred_date': expected_today,
        'preferred_time_start': context_default_time,
        'flexible_timing': 'on',
    })
    assert today_post.status_code == 302, f"Expected 302 redirect after booking, got {today_post.status_code}"
    
    today_booking = Booking.objects.filter(customer=customer, preferred_date=expected_today).order_by('-id').first()
    assert today_booking is not None, "Booking for today must be created"
    assert today_booking.preferred_date == now_local.date()
    assert today_booking.scheduled_start is not None
    assert today_booking.scheduled_end is not None
    assert today_booking.scheduled_end > today_booking.scheduled_start, "scheduled_end must be after scheduled_start"
    print(f"  --> Created Booking #{today_booking.id}:")
    print(f"      Date: {today_booking.preferred_date}")
    print(f"      Start Time: {today_booking.preferred_time_start}")
    print(f"      End Time: {today_booking.preferred_time_end}")
    print(f"      Scheduled Start: {today_booking.scheduled_start}")
    print(f"      Scheduled End: {today_booking.scheduled_end}")
    print("  [PASS] Test 6 passed.")

    # 7. Backend Validation: Future Date Booking Creation
    print("\n[TEST 7] Testing Booking Creation for Future Date (Preserving Advance Scheduling)...")
    future_date = (now_local.date() + timedelta(days=4))
    future_date_str = future_date.strftime('%Y-%m-%d')
    future_post = client.post('/book/', {
        'category': category.id,
        'issue_description': 'Future booking test description',
        'address': 'Vastrapur, Ahmedabad, Gujarat',
        'preferred_date': future_date_str,
        'preferred_time_start': '14:30',
        'preferred_time_end': '16:30',
    })
    assert future_post.status_code == 302, f"Expected 302 redirect after booking, got {future_post.status_code}"
    
    future_booking = Booking.objects.filter(customer=customer, preferred_date=future_date).first()
    assert future_booking is not None, "Booking for future date must be created"
    assert future_booking.preferred_date == future_date
    assert future_booking.preferred_time_start.strftime('%H:%M') == '14:30'
    assert future_booking.preferred_time_end.strftime('%H:%M') == '16:30'
    assert future_booking.scheduled_end > future_booking.scheduled_start
    print(f"  --> Created Future Booking #{future_booking.id} on {future_booking.preferred_date} ({future_booking.preferred_time_start} - {future_booking.preferred_time_end})")
    print("  [PASS] Test 7 passed.")

    # 8. Tracking Page Render Verification
    print("\n[TEST 8] Verifying Tracking Page Rendering & CSS Classes...")
    # Setup tracking session for today's booking
    TrackingSession.objects.filter(booking=today_booking).delete()
    track_resp = client.get(f'/customer/bookings/{today_booking.id}/track/')
    assert track_resp.status_code == 200, f"Expected 200, got {track_resp.status_code}"
    track_html = track_resp.content.decode('utf-8')
    assert 'telemetry-status-pending' in track_html, "Expected telemetry-status-pending class on tracking badge"
    assert 'id="trackingUpdated"' in track_html
    print("  --> Tracking page rendered 200 OK with clean CSS class bindings.")
    print("  [PASS] Test 8 passed.")

    # Clean up test fixtures
    Booking.objects.filter(customer=customer).delete()
    print("\n" + "=" * 70)
    print("ALL 8 BOOKING DATE/TIME & CSS AUDIT TESTS PASSED 100%!")
    print("=" * 70)


if __name__ == '__main__':
    run_datetime_and_css_tests()
