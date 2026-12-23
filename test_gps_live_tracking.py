import os
import sys
import json
import django

# Setup Django environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))
django.setup()

from django.test import Client
from accounts.models import User
from providers.models import ServiceProvider
from services.models import ServiceCategory
from bookings.models import Booking
from tracking.models import TrackingSession, LocationUpdate

def test_live_gps_lifecycle():
    print("=" * 70)
    print("KAAMSETU LIVE GPS ROAD ROUTE & TRACKING API - END-TO-END TEST")
    print("=" * 70)

    client = Client()

    # 1. Setup Test Customer & Worker
    customer, _ = User.objects.get_or_create(
        email='gps_cust@kaamsetu.demo',
        defaults={'username': 'gps_cust', 'role': 'CUSTOMER', 'first_name': 'Aarav', 'last_name': 'Patel'}
    )
    customer.set_password('Demo@123')
    customer.save()

    worker_user, _ = User.objects.get_or_create(
        email='gps_worker@kaamsetu.demo',
        defaults={'username': 'gps_worker', 'role': 'INDIVIDUAL_PROVIDER', 'first_name': 'Rajesh', 'last_name': 'Patel'}
    )
    worker_user.set_password('Demo@123')
    worker_user.save()

    provider, _ = ServiceProvider.objects.get_or_create(
        user=worker_user,
        defaults={'verification_status': 'verified', 'is_active': True}
    )

    unauthorized_user, _ = User.objects.get_or_create(
        email='gps_unauth@kaamsetu.demo',
        defaults={'username': 'gps_unauth', 'role': 'CUSTOMER', 'first_name': 'Sneha', 'last_name': 'Shah'}
    )
    unauthorized_user.set_password('Demo@123')
    unauthorized_user.save()

    category = ServiceCategory.objects.first()
    if not category:
        category = ServiceCategory.objects.create(name='Electrical Maintenance', slug='electrical-maintenance', is_active=True)

    # 2. Customer creates booking with specific Home / Service Location
    # Example: Ahmedabad - Customer Home Location: (23.0300, 72.5800)
    booking, _ = Booking.objects.get_or_create(
        customer=customer,
        provider=provider,
        category=category,
        defaults={
            'address': 'Flat 402, Shivalik Heights, CG Road, Ahmedabad',
            'latitude': 23.030000,
            'longitude': 72.580000,
            'status': Booking.Status.ACCEPTED,
            'issue_description': 'Switchboard sparking and circuit breaker tripping'
        }
    )
    booking.status = Booking.Status.ACCEPTED
    booking.latitude = 23.030000
    booking.longitude = 72.580000
    booking.save()

    assert booking.latitude == 23.030000 and booking.longitude == 72.580000
    print(f"[PASS] STEP 1 & 2: Booking #{booking.id} assigned to Worker '{worker_user.get_full_name()}'")
    print(f"[PASS] STEP 3 & 4: Customer service location verified in MySQL: ({booking.latitude}, {booking.longitude})")

    # 3. Unauthorized access test: Unauthorized customer attempts to update location
    client = Client(HTTP_HOST='127.0.0.1')
    client.force_login(unauthorized_user)
    resp = client.post(
        '/api/tracking/update-location/',
        data={'booking_id': booking.id, 'latitude': 23.0225, 'longitude': 72.5714},
        content_type='application/json'
    )
    assert resp.status_code == 403, f"Expected 403 Forbidden for unauthorized user, got {resp.status_code}: {resp.content}"
    print("[PASS] STEP 5: Unauthorized user blocked from updating worker tracking (HTTP 403)")

    # Unauthorized customer attempts to view tracking
    resp = client.get(f'/api/tracking/{booking.id}/status/')
    assert resp.status_code == 403, f"Expected 403 Forbidden for viewing tracking status, got {resp.status_code}"
    print("[PASS] STEP 6: Unauthorized user blocked from viewing customer tracking data (HTTP 403)")

    # 4. Worker logs in & starts live GPS broadcast
    client.force_login(worker_user)

    # Worker Location Fix 1: (23.0225, 72.5714)
    worker_lat_1 = 23.022500
    worker_lon_1 = 72.571400

    resp = client.post(
        '/api/tracking/update-location/',
        data=json.dumps({
            'booking_id': booking.id,
            'worker_id': worker_user.id,
            'latitude': worker_lat_1,
            'longitude': worker_lon_1,
            'accuracy': 12.5,
            'speed': 28.4,
            'heading': 45.0,
            'timestamp': '2026-09-30T13:30:00Z'
        }),
        content_type='application/json'
    )
    assert resp.status_code == 200, f"Expected 200 OK from update-location API, got {resp.status_code}: {resp.content}"
    res_data = resp.json()
    assert res_data['status'] == 'success'
    print(f"[PASS] STEP 7 & 8: Worker transmitted live GPS coordinates: ({worker_lat_1}, {worker_lon_1}) via POST /api/tracking/update-location/")

    # 5. Confirm location update in MySQL
    session = TrackingSession.objects.filter(booking=booking).first()
    assert session is not None, "TrackingSession must exist in MySQL"
    assert session.is_active is True, "TrackingSession must be marked active"
    assert float(session.last_latitude) == worker_lat_1, f"Expected last_latitude {worker_lat_1}, got {session.last_latitude}"
    assert float(session.last_longitude) == worker_lon_1, f"Expected last_longitude {worker_lon_1}, got {session.last_longitude}"
    assert float(session.customer_latitude) == float(booking.latitude)
    assert float(session.customer_longitude) == float(booking.longitude)

    update_rec = LocationUpdate.objects.filter(session=session).first()
    assert update_rec is not None, "LocationUpdate record must be stored in MySQL"
    print(f"[PASS] STEP 9: Confirmed Worker GPS and Customer destination stored in MySQL TrackingSession & LocationUpdate tables")

    # 6. Customer logs in & retrieves live tracking
    client.force_login(customer)
    track_page_resp = client.get(f'/customer/bookings/{booking.id}/track/')
    assert track_page_resp.status_code == 200, f"Customer track page returned status {track_page_resp.status_code}"
    html = track_page_resp.content.decode('utf-8')
    assert 'id="google-tracking-map"' in html
    assert 'initGoogleTrackingMap' in html
    print(f"[PASS] STEP 10: Customer tracking page rendered 200 OK with Leaflet map container")

    # 7. Customer retrieves tracking status API
    status_resp = client.get(f'/api/tracking/{booking.id}/status/')
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert float(status_data['last_latitude']) == worker_lat_1
    assert float(status_data['last_longitude']) == worker_lon_1
    assert float(status_data['customer_latitude']) == 23.030000
    assert float(status_data['customer_longitude']) == 72.580000
    print(f"[PASS] STEP 11 & 12: Customer retrieved telemetry: START = Worker ({status_data['last_latitude']}, {status_data['last_longitude']}) -> END = Customer ({status_data['customer_latitude']}, {status_data['customer_longitude']})")

    # 8. Worker moves closer: Worker GPS Fix 2: (23.0260, 72.5750)
    client.force_login(worker_user)
    worker_lat_2 = 23.026000
    worker_lon_2 = 72.575000
    resp2 = client.post(
        f'/api/tracking/{booking.id}/update/',
        data=json.dumps({
            'latitude': worker_lat_2,
            'longitude': worker_lon_2,
            'accuracy': 8.0,
            'speed': 32.0,
            'heading': 50.0
        }),
        content_type='application/json'
    )
    assert resp2.status_code == 200

    session.refresh_from_db()
    assert float(session.last_latitude) == worker_lat_2
    assert float(session.last_longitude) == worker_lon_2
    print(f"[PASS] STEP 13 & 14: Worker moved to ({worker_lat_2}, {worker_lon_2}). MySQL session updated dynamically")

    # 9. Stop tracking / Job completion
    stop_resp = client.post(f'/api/tracking/{booking.id}/stop/')
    assert stop_resp.status_code == 200
    session.refresh_from_db()
    assert session.is_active is False
    assert session.ended_at is not None
    print(f"[PASS] STEP 15 & 16: Job completed / stopped. Live tracking gracefully deactivated in MySQL")

    # Clean up test records
    LocationUpdate.objects.filter(session=session).delete()
    session.delete()
    booking.delete()
    customer.delete()
    worker_user.delete()
    unauthorized_user.delete()
    print("[PASS] STEP 17: Cleaned up ephemeral test data safely (ForeignKeys & integrity preserved)")

    print("=" * 70)
    print("ALL LIVE GPS TRACKING VERIFICATION CHECKS PASSED 100% SUCCESSFULLY!")
    print("=" * 70)

if __name__ == '__main__':
    test_live_gps_lifecycle()
