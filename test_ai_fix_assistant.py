import os
import sys
import django

# Setup Django environment
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BACKEND_DIR = os.path.join(BASE_DIR, 'backend')
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
django.setup()

from django.test import RequestFactory, Client
from django.contrib.auth import get_user_model
from django.contrib.messages import get_messages
from ai_diagnosis.services import analyze_issue
from ai_diagnosis.models import AIDiagnosis, EmergencyRequest
from bookings.models import Booking
from services.models import ServiceCategory
from providers.models import ServiceProvider
from web.views import ai_assistant_view, ai_emergency_request_view

User = get_user_model()

def run_tests():
    print("==================================================")
    print("STARTING KAAMSETU AI FIX ASSISTANT COMPREHENSIVE QA")
    print("==================================================")

    rf = RequestFactory()
    test_user, _ = User.objects.get_or_create(
        username='test_qa_user',
        defaults={
            'email': 'qa_ai_test@example.com',
            'phone': '9876543210',
            'role': 'CUSTOMER',
            'is_verified': True,
        }
    )

    # TEST 1: Low-risk problem (e.g., leaking tap)
    print("\n[TEST 1] Normal low-risk problem...")
    res1 = analyze_issue(text="My tap is leaking slightly from the spout", category_hint="plumbing")
    assert res1['severity'] == 'low', f"Expected low severity, got {res1['severity']}"
    assert res1['diy_guidance']['is_suitable_for_diy'] is True, "Expected DIY to be suitable for low-risk issue"
    assert len(res1['diy_guidance']['instructions']) > 0, "Expected step-by-step DIY instructions"
    assert "Stop" in res1['diy_guidance']['warning_notice'], "Expected safety stop condition in DIY guidance"
    assert res1['professional_assistance']['is_recommended'] is False or 'Plumber' in res1['professional_assistance']['recommended_service_name']
    print("[PASS] TEST 1: Problem identified, LOW severity, safe DIY guidance with stop condition.")

    # TEST 2: Medium problem
    print("\n[TEST 2] Medium problem...")
    res2 = analyze_issue(text="AC is not cooling properly and filter is dusty", category_hint="ac-refrigerator")
    assert res2['severity'] in ['medium', 'low'], f"Expected medium/low severity, got {res2['severity']}"
    assert 'safety_risk' in res2 and len(res2['safety_risk']) > 0
    assert res2['professional_assistance']['recommended_service_name'] != ''
    print("[PASS] TEST 2: Medium problem analysis, safety guidance and professional recommendation present.")

    # TEST 3: High-risk electrical issue
    print("\n[TEST 3] High-risk electrical issue...")
    res3 = analyze_issue(text="The main MCB circuit breaker trips repeatedly and socket gets very hot", category_hint="electrical")
    assert res3['severity'] in ['high', 'emergency'], f"Expected high/emergency severity, got {res3['severity']}"
    assert res3['diy_guidance']['is_suitable_for_diy'] is False, "Dangerous DIY must NOT be provided for high risk electrical faults"
    assert "not recommended" in res3['diy_guidance']['warning_notice'].lower(), "Clear warning against dangerous DIY required"
    assert res3['professional_assistance']['is_recommended'] is True
    print("[PASS] TEST 3: High risk electrical detected, dangerous DIY withheld, certified electrician advised.")

    # TEST 4: Gas/fire/emergency condition
    print("\n[TEST 4] Gas/fire/emergency condition...")
    res4 = analyze_issue(text="Heavy gas leakage smell in the kitchen and cylinder valve is hissing", category_hint="")
    assert res4['severity'] == 'emergency', f"Expected emergency severity, got {res4['severity']}"
    assert res4['emergency_guidance']['is_emergency'] is True
    assert "112" in res4['emergency_guidance']['helpline'], "Expected 112 emergency helpline"
    assert res4['diy_guidance']['is_suitable_for_diy'] is False
    assert res4['emergency_guidance']['can_request_emergency_service'] is True
    print("[PASS] TEST 4: EMERGENCY condition detected, 112 guidance given, emergency dispatch enabled.")

    # TEST 5: Invalid/empty submission validation error
    print("\n[TEST 5] Empty submission validation...")
    req_empty = rf.post('/ai-assistant/', {'text': '', 'category': ''})
    req_empty.user = test_user
    # Add session and messages support
    from django.contrib.sessions.middleware import SessionMiddleware
    from django.contrib.messages.middleware import MessageMiddleware
    SessionMiddleware(lambda r: None).process_request(req_empty)
    req_empty.session.save()
    MessageMiddleware(lambda r: None).process_request(req_empty)

    resp_empty = ai_assistant_view(req_empty)
    messages = list(get_messages(req_empty))
    assert any("provide a description" in m.message.lower() for m in messages), "Expected validation error message"
    print("[PASS] TEST 5: Empty submission triggers friendly validation message without crash.")

    # TEST 6: AI Fix View & MySQL persistence
    print("\n[TEST 6] AI Fix submission and MySQL persistence...")
    req_valid = rf.post('/ai-assistant/', {'text': 'Sparks coming out of bedroom wall socket', 'category': 'electrical'})
    req_valid.user = test_user
    SessionMiddleware(lambda r: None).process_request(req_valid)
    req_valid.session.save()
    MessageMiddleware(lambda r: None).process_request(req_valid)

    resp_valid = ai_assistant_view(req_valid)
    assert resp_valid.status_code == 200, f"Expected 200 OK, got {resp_valid.status_code}"
    diag = AIDiagnosis.objects.filter(user=test_user).order_by('-created_at').first()
    assert diag is not None, "AIDiagnosis record must be saved in MySQL"
    assert diag.severity in ['high', 'emergency'], f"Expected high/emergency in DB, got {diag.severity}"
    print(f"[PASS] TEST 6: AIDiagnosis #{diag.id} created and verified in MySQL.")

    # TEST 7: Emergency Request Creation & Duplicate Prevention
    print("\n[TEST 7] Emergency request dispatch and duplicate prevention...")
    req_emg1 = rf.post('/ai-assistant/emergency-request/', {
        'diagnosis_id': str(diag.id),
        'problem_description': 'Urgent electrical sparks and smoke in bedroom socket',
        'category': 'electrical',
        'address': 'Flat 402, Satellite, Ahmedabad',
        'phone': '9876543210'
    })
    req_emg1.user = test_user
    SessionMiddleware(lambda r: None).process_request(req_emg1)
    req_emg1.session.save()
    MessageMiddleware(lambda r: None).process_request(req_emg1)

    resp_emg1 = ai_emergency_request_view(req_emg1)
    assert resp_emg1.status_code == 302, f"Expected 302 redirect, got {resp_emg1.status_code}"

    emg_record = EmergencyRequest.objects.filter(user=test_user).order_by('-created_at').first()
    assert emg_record is not None, "EmergencyRequest record must exist in MySQL"
    assert emg_record.booking is not None, "Emergency Booking must be linked"
    print(f"[PASS] EmergencyRequest #{emg_record.id} created and linked to Booking #{emg_record.booking.id}.")

    # Duplicate check: Submitting again immediately must be intercepted
    print("Testing duplicate prevention within 10 minutes...")
    req_emg_dup = rf.post('/ai-assistant/emergency-request/', {
        'diagnosis_id': str(diag.id),
        'problem_description': 'Urgent electrical sparks and smoke in bedroom socket',
        'category': 'electrical',
    })
    req_emg_dup.user = test_user
    SessionMiddleware(lambda r: None).process_request(req_emg_dup)
    req_emg_dup.session.save()
    MessageMiddleware(lambda r: None).process_request(req_emg_dup)

    resp_emg_dup = ai_emergency_request_view(req_emg_dup)
    dup_messages = list(get_messages(req_emg_dup))
    assert any("already have an active emergency request" in m.message.lower() for m in dup_messages), "Duplicate request should be intercepted"
    print("[PASS] Duplicate prevention verified! Duplicate emergency request intercepted cleanly.")

    # Clean up test artifacts
    from notifications.models import Notification
    Notification.objects.filter(title__icontains='Emergency').delete()
    EmergencyRequest.objects.filter(user=test_user).delete()
    Booking.objects.filter(customer=test_user).delete()
    AIDiagnosis.objects.filter(user=test_user).delete()
    test_user.delete()
    print("[PASS] Test cleanup completed cleanly.")

    print("\n==================================================")
    print("ALL 7 TEST SUITES PASSED FLAWLESSLY (100% SUCCESS)!")
    print("==================================================")

if __name__ == '__main__':
    run_tests()
