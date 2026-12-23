import os
import sys
import django

sys.path.insert(0, os.path.abspath('backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
django.setup()

from django.test import Client
from django.contrib.auth import get_user_model
from web.views import get_role_redirect_url

User = get_user_model()

def test_auth_flows():
    print("=" * 75)
    print("KAAMSETU AUTHENTICATION & DEMO CREDENTIALS VERIFICATION SUITE")
    print("=" * 75)

    client = Client()

    # 1. Verify ?demo= query parameter shortcut is completely REMOVED and inoperable
    print("\n--- TEST 1: Quick Demo Login Bypass Removal ---")
    resp_demo = client.get('/login/?demo=admin')
    assert resp_demo.status_code == 200, f"Expected 200 on /login/?demo=admin, got {resp_demo.status_code}"
    # User should NOT be authenticated
    assert '_auth_user_id' not in client.session, "SECURITY FAILURE: ?demo=admin still logged the user in!"
    print("[PASS] ?demo=admin does NOT bypass authentication (user remains unauthenticated on login page).")

    resp_demo_cust = client.get('/login/?demo=customer')
    assert '_auth_user_id' not in client.session, "SECURITY FAILURE: ?demo=customer still logged the user in!"
    print("[PASS] ?demo=customer does NOT bypass authentication.")

    # 2. Verify 1-Click Role Login buttons do not exist in rendered login page
    print("\n--- TEST 2: Template Cleanliness (No 1-Click Role Login in HTML) ---")
    login_html = resp_demo.content.decode('utf-8')
    assert '1-Click Role Login' not in login_html, "Found '1-Click Role Login' in rendered HTML!"
    assert '⚡ 1-Click Role Login' not in login_html, "Found '⚡ 1-Click Role Login' in rendered HTML!"
    assert 'Standard Password for all' not in login_html, "Found 'Standard Password for all' in rendered HTML!"
    assert '?demo=admin' not in login_html, "Found '?demo=admin' link in rendered HTML!"
    assert '?demo=customer' not in login_html, "Found '?demo=customer' link in rendered HTML!"
    print("[PASS] Verified login.html renders NO 1-Click buttons, NO ?demo= links, and NO standard password leak.")

    # 3. Test regular login form for all demo roles
    print("\n--- TEST 3: Regular Form Authentication for All Roles ---")
    roles_to_test = [
        {
            'category': 'SUPER ADMIN',
            'username': 'admin',
            'email': 'admin@kaamsetu.demo',
            'password': 'Demo@123',
            'expected_role': 'ADMIN',
            'expected_redirect': '/admin-dashboard/',
        },
        {
            'category': 'CUSTOMER',
            'username': 'customer1',
            'email': 'customer1@kaamsetu.demo',
            'password': 'Demo@123',
            'expected_role': 'CUSTOMER',
            'expected_redirect': '/customer/',
        },
        {
            'category': 'TECHNICIAN / WORKER',
            'username': 'provider1',
            'email': 'provider1@kaamsetu.demo',
            'password': 'Demo@123',
            'expected_role': 'INDIVIDUAL_PROVIDER',
            'expected_redirect': '/provider/',
        },
        {
            'category': 'ENTERPRISE PARTNER / COMPANY',
            'username': 'partner1',
            'email': 'partner1@kaamsetu.demo',
            'password': 'Demo@123',
            'expected_role': 'THIRD_PARTY_PARTNER',
            'expected_redirect': '/partner/',
        },
        {
            'category': 'SUPPORT DESK AGENT',
            'username': 'support1',
            'email': 'support1@kaamsetu.demo',
            'password': 'Demo@123',
            'expected_role': 'SUPPORT_AGENT',
            'expected_redirect': '/support-desk/',
        },
    ]

    for item in roles_to_test:
        cat = item['category']
        user = User.objects.filter(username=item['username']).first()
        assert user is not None, f"Account {item['username']} does not exist in DB!"
        assert user.is_active is True, f"Account {item['username']} is inactive!"
        assert user.role == item['expected_role'], f"Account {item['username']} role mismatch: {user.role} != {item['expected_role']}"

        # Test login via username
        c = Client()
        resp_user = c.post('/login/', {'username': item['username'], 'password': item['password']}, follow=False)
        assert resp_user.status_code == 302, f"{cat} login via username failed, status {resp_user.status_code}"
        assert resp_user.url == item['expected_redirect'], f"{cat} redirect mismatch: {resp_user.url} != {item['expected_redirect']}"

        # Test login via email
        c_email = Client()
        resp_email = c_email.post('/login/', {'username': item['email'], 'password': item['password']}, follow=False)
        assert resp_email.status_code == 302, f"{cat} login via email failed, status {resp_email.status_code}"
        assert resp_email.url == item['expected_redirect'], f"{cat} redirect mismatch: {resp_email.url} != {item['expected_redirect']}"

        print(f"[PASS] {cat}: Successfully logged in using username '{item['username']}' and email '{item['email']}' -> Redirected to {item['expected_redirect']}")

    # 4. Test invalid credentials rejection
    print("\n--- TEST 4: Invalid Password Rejection ---")
    c_bad = Client()
    resp_bad = c_bad.post('/login/', {'username': 'customer1', 'password': 'WrongPassword999'}, follow=True)
    assert '_auth_user_id' not in c_bad.session, "User logged in with wrong password!"
    bad_content = resp_bad.content.decode('utf-8')
    assert 'Invalid username/email or password' in bad_content or 'wrong' in bad_content.lower(), "Error message missing on bad credentials"
    print("[PASS] Invalid password rejected with proper error message.")

    # 5. Test inactive account rejection
    print("\n--- TEST 5: Inactive Account Rejection ---")
    inactive_user = User.objects.filter(username='inactive_test_user').first()
    if not inactive_user:
        inactive_user = User.objects.create_user(
            username='inactive_test_user',
            email='inactive@example.com',
            password='TestPassword@123',
            role='CUSTOMER',
            is_active=False
        )
    else:
        inactive_user.is_active = False
        inactive_user.set_password('TestPassword@123')
        inactive_user.save()

    c_inactive = Client()
    resp_inactive = c_inactive.post('/login/', {'username': 'inactive_test_user', 'password': 'TestPassword@123'}, follow=True)
    assert '_auth_user_id' not in c_inactive.session, "Inactive user was able to log in!"
    print("[PASS] Inactive user blocked from logging in.")

    # Clean up test user
    inactive_user.delete()

    print("\n" + "=" * 75)
    print("ALL AUTHENTICATION & DEMO CREDENTIAL TESTS PASSED 100%!")
    print("=" * 75)

if __name__ == '__main__':
    test_auth_flows()
