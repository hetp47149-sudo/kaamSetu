import os
import sys
from decimal import Decimal

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
sys.path.insert(0, os.path.abspath('backend'))

import django
django.setup()

from django.test import RequestFactory
from django.contrib.auth import get_user_model
from django.contrib.messages.storage.fallback import FallbackStorage
from rest_framework.test import APIRequestFactory, force_authenticate

from bookings.models import Booking
from tracking.models import TrackingSession, LocationUpdate
from tracking.views import RouteCalculationView, decode_google_polyline, UpdateLocationView
from web.views import tracking_view

User = get_user_model()


def run_tests():
    print("=" * 70)
    print("KAAMSETU — GOOGLE MAPS PLATFORM & ROUTE ENGINE TEST SUITE")
    print("=" * 70)

    # 1. Polyline Decoder Test
    print("\n[TEST 1] Testing Google Polyline Decoding Algorithm...")
    # Standard Google polyline string for: [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]
    sample_poly = "_p~iF~ps|U_ulLnnqC_mqNvxq`@"
    decoded = decode_google_polyline(sample_poly)
    assert len(decoded) == 3, f"Expected 3 points, got {len(decoded)}"
    assert round(decoded[0][0], 1) == 38.5, f"Expected 38.5, got {decoded[0][0]}"
    assert round(decoded[0][1], 1) == -120.2, f"Expected -120.2, got {decoded[0][1]}"
    print("  --> Polyline decoder accurately decoded Google polyline:", decoded)
    print("  [PASS] Test 1 passed.")

    # 2. Setup Test Data
    print("\n[TEST 2] Setting up Test Booking & User Fixtures...")
    customer, _ = User.objects.get_or_create(
        phone='9898000001',
        defaults={'username': 'maps_test_cust', 'role': 'CUSTOMER', 'first_name': 'Aarav'}
    )
    provider_user, _ = User.objects.get_or_create(
        phone='9898000002',
        defaults={'username': 'maps_test_prov', 'role': 'INDIVIDUAL_PROVIDER', 'first_name': 'Ramesh'}
    )
    other_user, _ = User.objects.get_or_create(
        phone='9898000003',
        defaults={'username': 'maps_test_unauth', 'role': 'CUSTOMER', 'first_name': 'Stranger'}
    )
    admin_user, _ = User.objects.get_or_create(
        phone='9898000004',
        defaults={'username': 'maps_test_admin', 'role': 'ADMIN', 'first_name': 'Admin', 'is_staff': True}
    )

    from providers.models import ServiceProvider
    provider_prof, _ = ServiceProvider.objects.get_or_create(
        user=provider_user,
        defaults={'experience_years': 5, 'is_active': True}
    )

    from services.models import ServiceCategory
    category = ServiceCategory.objects.filter(is_active=True).exclude(slug__icontains='test').first()
    if not category:
        category = ServiceCategory.objects.first()

    booking, _ = Booking.objects.get_or_create(
        customer=customer,
        category=category,
        defaults={
            'provider': provider_prof,
            'address': 'Ellisbridge, Ahmedabad, Gujarat',
            'latitude': Decimal('23.022500'),
            'longitude': Decimal('72.571400'),
            'issue_description': 'Pipe leakage testing in bathroom',
            'status': 'on_the_way',
            'estimated_price_min': Decimal('300.00'),
            'estimated_price_max': Decimal('600.00'),
        }
    )
    # Ensure coordinates are populated
    booking.latitude = Decimal('23.022500')
    booking.longitude = Decimal('72.571400')
    booking.status = 'on_the_way'
    booking.provider = provider_prof
    booking.save()

    # Clear prior tracking sessions for this booking
    TrackingSession.objects.filter(booking=booking).delete()
    print("  --> Fixtures initialized. Booking ID:", booking.id)
    print("  [PASS] Test 2 passed.")

    # 3. Test tracking_view: No Fake Coordinates
    print("\n[TEST 3] Testing tracking_view (Verifying Zero Fake Coordinates/Offsets)...")
    rf = RequestFactory()
    req = rf.get(f'/tracking/{booking.id}/')
    req.user = customer
    # Attach session & messages support
    setattr(req, 'session', {})
    messages = FallbackStorage(req)
    setattr(req, '_messages', messages)

    resp = tracking_view(req, booking.id)
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"

    session = TrackingSession.objects.get(booking=booking)
    assert session.last_latitude is None, f"Expected last_latitude=None, got {session.last_latitude}"
    assert session.last_longitude is None, f"Expected last_longitude=None, got {session.last_longitude}"
    assert session.eta_minutes is None, f"Expected eta_minutes=None, got {session.eta_minutes}"
    assert session.distance_km is None, f"Expected distance_km=None, got {session.distance_km}"
    assert session.is_demo_mode is False, f"Expected is_demo_mode=False, got {session.is_demo_mode}"
    print("  --> Verified initial tracking session is completely clean (last_lat=None, eta=None, demo=False).")
    print("  [PASS] Test 3 passed.")

    # 4. Test tracking_view Permissions
    print("\n[TEST 4] Testing tracking_view Authorization Control...")
    unauth_req = rf.get(f'/tracking/{booking.id}/')
    unauth_req.user = other_user
    setattr(unauth_req, 'session', {})
    setattr(unauth_req, '_messages', FallbackStorage(unauth_req))

    unauth_resp = tracking_view(unauth_req, booking.id)
    assert unauth_resp.status_code == 302, f"Expected 302 redirect for unauthorized user, got {unauth_resp.status_code}"
    print("  --> Unauthorized user correctly blocked from tracking.")
    print("  [PASS] Test 4 passed.")

    # 5. Test RouteCalculationView: Pending Departure
    print("\n[TEST 5] Testing RouteCalculationView before Worker Broadcast (Pending Departure)...")
    api_rf = APIRequestFactory()
    route_view = RouteCalculationView.as_view()

    req = api_rf.get(f'/api/tracking/{booking.id}/route/')
    force_authenticate(req, user=customer)
    route_resp = route_view(req, booking_id=booking.id)
    assert route_resp.status_code == 200, f"Expected 200, got {route_resp.status_code}"
    data = route_resp.data
    assert data.get('status') == 'pending_departure', f"Expected pending_departure, got {data.get('status')}"
    assert 'customer_location' in data, "Expected customer_location in pending response"
    print("  --> Correctly reported pending_departure status when provider has not broadcasted GPS.")
    print("  [PASS] Test 5 passed.")

    # 6. Test Worker GPS Update
    print("\n[TEST 6] Testing Worker GPS Update Endpoint...")
    update_view = UpdateLocationView.as_view()
    # Provider updates location from Ashram Road, Ahmedabad
    prov_lat = 23.0335
    prov_lon = 72.5695
    update_req = api_rf.post(
        f'/api/tracking/{booking.id}/update/',
        {'latitude': prov_lat, 'longitude': prov_lon, 'heading': 45.0, 'speed': 28.5},
        format='json'
    )
    force_authenticate(update_req, user=provider_user)
    update_resp = update_view(update_req, booking_id=booking.id)
    assert update_resp.status_code == 200, f"Expected 200, got {update_resp.status_code}"
    session.refresh_from_db()
    assert float(session.last_latitude) == prov_lat
    assert float(session.last_longitude) == prov_lon
    print("  --> Provider GPS coordinates recorded in DB session successfully.")
    print("  [PASS] Test 6 passed.")

    # 7. Test RouteCalculationView: Real Road Route & Fallback
    print("\n[TEST 7] Testing RouteCalculationView Real-Road Routing...")
    req = api_rf.get(f'/api/tracking/{booking.id}/route/')
    force_authenticate(req, user=customer)
    route_resp = route_view(req, booking_id=booking.id)
    assert route_resp.status_code == 200, f"Expected 200, got {route_resp.status_code}"
    rdata = route_resp.data
    assert rdata.get('status') == 'success', f"Expected status success, got {rdata.get('status')}"
    assert 'polyline' in rdata, "Expected polyline in route data"
    assert len(rdata['polyline']) > 1, f"Expected polyline points > 1, got {len(rdata['polyline'])}"
    assert rdata.get('distance_km') > 0, f"Expected distance_km > 0, got {rdata.get('distance_km')}"
    assert rdata.get('eta_minutes') > 0, f"Expected eta_minutes > 0, got {rdata.get('eta_minutes')}"
    print(f"  --> Route successfully calculated via engine: '{rdata.get('engine')}':")
    print(f"      Distance: {rdata.get('distance_km')} km ({rdata.get('distance_text')})")
    print(f"      ETA: {rdata.get('eta_minutes')} min ({rdata.get('duration_text')})")
    print(f"      Polyline coordinates count: {len(rdata['polyline'])}")
    print(f"      Navigation steps count: {len(rdata.get('steps', []))}")

    # Check TrackingSession persistence
    session.refresh_from_db()
    assert session.distance_km == Decimal(str(rdata['distance_km']))
    assert session.eta_minutes == rdata['eta_minutes']
    print("  --> TrackingSession in MySQL updated with calculated distance and ETA.")
    print("  [PASS] Test 7 passed.")

    # 8. Test RouteCalculationView Security (Unauthorized User)
    print("\n[TEST 8] Testing RouteCalculationView Security (Unauthorized User Blocked)...")
    sec_req = api_rf.get(f'/api/tracking/{booking.id}/route/')
    force_authenticate(sec_req, user=other_user)
    sec_resp = route_view(sec_req, booking_id=booking.id)
    assert sec_resp.status_code == 403, f"Expected 403 Forbidden, got {sec_resp.status_code}"
    print("  --> Unauthorized access safely rejected with 403 Forbidden.")
    print("  [PASS] Test 8 passed.")

    print("\n" + "=" * 70)
    print("ALL 8 GOOGLE MAPS ENGINE TESTS PASSED 100%!")
    print("=" * 70)


if __name__ == '__main__':
    run_tests()
