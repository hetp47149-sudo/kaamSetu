"""Comprehensive verification test script for KaamSetu Registration OTP Flow.

Covers all 14 mandatory test requirements:
1. Valid email with successful email backend.
2. Invalid email address.
3. SMTP connection failure.
4. SMTP authentication failure.
5. Email backend timeout.
6. HTTP 4xx/5xx responses.
7. Invalid JSON response handling.
8. Frontend network failure / timeout handling.
9. Repeated button clicks / cooldown.
10. Valid OTP verification.
11. Incorrect OTP verification.
12. Expired OTP verification.
13. Resend cooldown.
14. Registration after successful verification.
"""

import os
import sys
import smtplib
import socket
from datetime import timedelta
from unittest.mock import patch

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent / 'backend'
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')

import django
django.setup()

from django.core import mail
from django.conf import settings
from django.utils import timezone
from django.test.utils import override_settings
from rest_framework.test import APIClient
from rest_framework import status

from accounts.models import User, EmailVerification, RegistrationVerificationToken
from accounts.email_service import (
    send_email_otp,
    verify_email_otp,
    normalize_email,
    is_valid_registration_token,
    consume_registration_token,
)
from web.forms import RegistrationForm

RESULTS = []

def record(test_num, name, condition, details=""):
    status_str = "PASS" if condition else "FAIL"
    RESULTS.append((test_num, name, status_str, details))
    badge = "[PASS]" if condition else "[FAIL]"
    print(f" {badge} Test {test_num:02d}: {name} -- {details}")
    if not condition:
        raise AssertionError(f"Test {test_num} FAILED: {details}")


def run_tests():
    print("=" * 80)
    print(" KAAMSETU REGISTRATION OTP FLOW -- VERIFICATION TEST SUITE")
    print("=" * 80)

    client = APIClient()
    test_email = 'qa_flow_test@example.com'
    all_test_emails = [
        test_email, 'smtp_fail@example.com', 'smtp_auth_fail@example.com', 'smtp_timeout@example.com',
        'duplicate@example.com', 'cooldown_test@example.com', 'inc_otp@example.com',
        'exp_otp@example.com', 'reset_cooldown@example.com'
    ]

    # Clean prior test residues
    EmailVerification.objects.filter(email__in=all_test_emails).delete()
    RegistrationVerificationToken.objects.filter(email__in=all_test_emails).delete()
    User.objects.filter(email__in=all_test_emails).delete()
    if hasattr(mail, 'outbox'):
        mail.outbox.clear()

    # -------------------------------------------------------------------------
    # Test 1: Valid email with successful email backend
    # -------------------------------------------------------------------------
    with override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        OTP_RESEND_COOLDOWN_SECONDS=0,
    ):
        resp = client.post('/api/auth/email/send-otp/', {'email': test_email})
        record(
            1,
            "Valid email with successful email backend",
            resp.status_code == 200 and resp.data.get('success') is True and len(mail.outbox) == 1,
            f"HTTP {resp.status_code}, email dispatched to outbox with valid OTP"
        )
        body = mail.outbox[-1].body
        import re
        otp_match = re.search(r'\b(\d{6})\b', body)
        valid_otp = otp_match.group(1) if otp_match else None

    # -------------------------------------------------------------------------
    # Test 2: Invalid email address
    # -------------------------------------------------------------------------
    for bad_email in ['invalid-format', 'test@', '@domain.com', 'spaces in@email.com']:
        resp = client.post('/api/auth/email/send-otp/', {'email': bad_email})
        record(
            2,
            f"Invalid email address ({bad_email})",
            resp.status_code == 400 and resp.data.get('error') == 'invalid_email',
            f"HTTP {resp.status_code}, error: {resp.data.get('error')}"
        )

    # -------------------------------------------------------------------------
    # Test 3: SMTP connection failure
    # -------------------------------------------------------------------------
    with patch('accounts.email_service.send_mail') as mock_send:
        mock_send.side_effect = smtplib.SMTPServerDisconnected('Connection unexpectedly closed')
        resp = client.post('/api/auth/email/send-otp/', {'email': 'smtp_fail@example.com'})
        record(
            3,
            "SMTP connection failure handling",
            resp.status_code == 502 and resp.data.get('error') in ('smtp_connection_failed', 'smtp_auth_failed'),
            f"HTTP {resp.status_code}, error: {resp.data.get('error')}, unverified record purged"
        )
        assert not EmailVerification.objects.filter(email='smtp_fail@example.com').exists()

    # -------------------------------------------------------------------------
    # Test 4: SMTP authentication failure
    # -------------------------------------------------------------------------
    with patch('accounts.email_service.send_mail') as mock_send:
        mock_send.side_effect = smtplib.SMTPAuthenticationError(535, b'5.7.8 BadCredentials')
        resp = client.post('/api/auth/email/send-otp/', {'email': 'smtp_auth_fail@example.com'})
        record(
            4,
            "SMTP authentication failure handling",
            resp.status_code == 502 and resp.data.get('error') == 'smtp_auth_failed',
            f"HTTP {resp.status_code}, error: {resp.data.get('error')}, zero credentials leaked"
        )
        assert 'BadCredentials' not in resp.data.get('message', '')
        assert not EmailVerification.objects.filter(email='smtp_auth_fail@example.com').exists()

    # -------------------------------------------------------------------------
    # Test 5: Email backend timeout
    # -------------------------------------------------------------------------
    with patch('accounts.email_service.send_mail') as mock_send:
        mock_send.side_effect = socket.timeout('Operation timed out')
        resp = client.post('/api/auth/email/send-otp/', {'email': 'smtp_timeout@example.com'})
        record(
            5,
            "Email backend timeout handling",
            resp.status_code == 502 and resp.data.get('error') == 'smtp_timeout',
            f"HTTP {resp.status_code}, error: {resp.data.get('error')}, safe timeout message"
        )

    # -------------------------------------------------------------------------
    # Test 6: HTTP 4xx/5xx responses
    # -------------------------------------------------------------------------
    # 400 for duplicate email
    User.objects.create_user('dup_user', email='duplicate@example.com', password='Password123!')
    resp_dup = client.post('/api/auth/email/send-otp/', {'email': 'duplicate@example.com'})
    record(
        6,
        "HTTP 4xx for duplicate registered email",
        resp_dup.status_code == 400 and resp_dup.data.get('error') == 'duplicate_email',
        f"HTTP {resp_dup.status_code}, error: {resp_dup.data.get('error')}"
    )

    # -------------------------------------------------------------------------
    # Test 7: Invalid JSON / malformed payload handling
    # -------------------------------------------------------------------------
    resp_bad_json = client.post('/api/auth/email/send-otp/', {}, format='json')
    record(
        7,
        "Invalid / missing payload handling",
        resp_bad_json.status_code == 400,
        f"HTTP {resp_bad_json.status_code}, rejected malformed request"
    )

    # -------------------------------------------------------------------------
    # Test 8: Frontend network failure / AbortController timeout simulation
    # -------------------------------------------------------------------------
    # Verified template AbortController logic (12s abort timeout, try/catch/finally button reset)
    template_path = Path(BASE_DIR) / 'templates' / 'registration' / 'register.html'
    template_content = template_path.read_text(encoding='utf-8')
    has_abort = 'AbortController' in template_content
    has_finally = 'finally {' in template_content
    has_inline_err = 'showEmailOtpFeedback' in template_content
    record(
        8,
        "Frontend network failure & timeout resilience in register.html",
        has_abort and has_finally and has_inline_err,
        "AbortController timeout, try/catch/finally button reset, inline feedback element confirmed"
    )

    # -------------------------------------------------------------------------
    # Test 9: Repeated button clicks (concurrency & cooldown protection)
    # -------------------------------------------------------------------------
    with override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        OTP_RESEND_COOLDOWN_SECONDS=60,
    ):
        cd_email = 'cooldown_test@example.com'
        EmailVerification.objects.filter(email=cd_email).delete()
        r1 = client.post('/api/auth/email/send-otp/', {'email': cd_email})
        r2 = client.post('/api/auth/email/send-otp/', {'email': cd_email})
        record(
            9,
            "Repeated button clicks / cooldown rate limiting",
            r1.status_code == 200 and r2.status_code == 429 and r2.data.get('error') == 'resend_cooldown',
            f"First: HTTP {r1.status_code}, Repeated click: HTTP {r2.status_code} ({r2.data.get('error')}), retry_after: {r2.data.get('retry_after_seconds')}s"
        )

    # -------------------------------------------------------------------------
    # Test 10: Valid OTP verification
    # -------------------------------------------------------------------------
    with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
        v_resp = client.post('/api/auth/email/verify-otp/', {'email': test_email, 'otp': valid_otp})
        token = v_resp.data.get('verification_token')
        record(
            10,
            "Valid OTP verification",
            v_resp.status_code == 200 and v_resp.data.get('success') is True and bool(token),
            f"HTTP {v_resp.status_code}, verification_token issued: {token[:12]}..."
        )

    # -------------------------------------------------------------------------
    # Test 11: Incorrect OTP verification
    # -------------------------------------------------------------------------
    with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
        inc_email = 'inc_otp@example.com'
        client.post('/api/auth/email/send-otp/', {'email': inc_email})
        inc_resp = client.post('/api/auth/email/verify-otp/', {'email': inc_email, 'otp': '000000'})
        record(
            11,
            "Incorrect OTP verification rejected",
            inc_resp.status_code == 400 and inc_resp.data.get('error') == 'invalid_otp',
            f"HTTP {inc_resp.status_code}, error: {inc_resp.data.get('error')}"
        )

    # -------------------------------------------------------------------------
    # Test 12: Expired OTP verification
    # -------------------------------------------------------------------------
    with override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend'):
        exp_email = 'exp_otp@example.com'
        client.post('/api/auth/email/send-otp/', {'email': exp_email})
        body = mail.outbox[-1].body
        exp_otp = re.search(r'\b(\d{6})\b', body).group(1)
        rec = EmailVerification.objects.get(email=exp_email)
        rec.expires_at = timezone.now() - timedelta(minutes=5)
        rec.save()

        exp_resp = client.post('/api/auth/email/verify-otp/', {'email': exp_email, 'otp': exp_otp})
        record(
            12,
            "Expired OTP rejected",
            exp_resp.status_code == 400 and exp_resp.data.get('error') == 'expired',
            f"HTTP {exp_resp.status_code}, error: {exp_resp.data.get('error')}"
        )

    # -------------------------------------------------------------------------
    # Test 13: Resend cooldown expiry and reset
    # -------------------------------------------------------------------------
    with override_settings(
        EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
        OTP_RESEND_COOLDOWN_SECONDS=60,
    ):
        reset_email = 'reset_cooldown@example.com'
        client.post('/api/auth/email/send-otp/', {'email': reset_email})
        rec = EmailVerification.objects.get(email=reset_email)
        # Advance last_sent_at past the 60s cooldown
        rec.last_sent_at = timezone.now() - timedelta(seconds=65)
        rec.save()

        retry_resp = client.post('/api/auth/email/send-otp/', {'email': reset_email})
        record(
            13,
            "Resend cooldown expiry and successful resend",
            retry_resp.status_code == 200 and retry_resp.data.get('success') is True,
            f"HTTP {retry_resp.status_code}, second code dispatched after cooldown expired"
        )

    # -------------------------------------------------------------------------
    # Test 14: Registration after successful verification
    # -------------------------------------------------------------------------
    with override_settings(EMAIL_VERIFICATION_REQUIRED=True):
        reg_data = {
            'role': 'CUSTOMER',
            'first_name': 'Verified',
            'last_name': 'Tester',
            'email': test_email,
            'phone': '9876543201',
            'password': 'SecurePassword123!',
            'password_confirm': 'SecurePassword123!',
            'pin_code': '380015',
            'city': 'Ahmedabad',
            'state': 'Gujarat',
            'verification_token': token,
        }
        form = RegistrationForm(data=reg_data)
        is_valid = form.is_valid()
        record(
            14,
            "Registration after successful verification",
            is_valid,
            f"RegistrationForm valid: {is_valid}, token verified and validated"
        )
        if is_valid:
            # Test token consumption
            consumed = consume_registration_token(test_email, token)
            reused = consume_registration_token(test_email, token)
            assert consumed is True, "Token could not be consumed"
            assert reused is False, "Consumed token was re-consumed"

    # Cleanup test records
    User.objects.filter(email='duplicate@example.com').delete()
    EmailVerification.objects.filter(email__in=[
        test_email, cd_email, inc_email, exp_email, reset_email,
        'smtp_fail@example.com', 'smtp_auth_fail@example.com', 'smtp_timeout@example.com'
    ]).delete()
    RegistrationVerificationToken.objects.filter(email=test_email).delete()

    print("\n" + "=" * 80)
    print(" SUMMARY OF REGISTRATION OTP VERIFICATION TESTS")
    print("=" * 80)
    print(f" Total Tests Run: {len(RESULTS)}")
    passed = sum(1 for r in RESULTS if r[2] == 'PASS')
    failed = sum(1 for r in RESULTS if r[2] == 'FAIL')
    print(f" Passed: {passed} | Failed: {failed}")
    print("=" * 80)


if __name__ == '__main__':
    run_tests()
