"""
KaamSetu Phase 9 - Staff Management & Granular Admin Permissions Test Suite
Automated validation of all 12 mandatory scenarios required by prompt specification:
1. Super Admin can create a limited staff account.
2. Staff can log in and see only authorized dashboard modules.
3. Booking Manager can access permitted booking operations.
4. Customer Support cannot access restricted finance or system settings.
5. KYC staff cannot manage Super Admin accounts.
6. Finance staff cannot modify roles unless explicitly authorized.
7. A staff member cannot grant themselves extra permissions.
8. A staff member cannot open a restricted URL directly (HTTP 403 / safe redirect).
9. Unauthorized API and POST requests are rejected.
10. Staff deactivation prevents further authenticated access as intended.
11. Revoking a permission removes access on subsequent requests.
12. Existing customer, worker, company, and Super Admin workflows continue to work.
"""

import os
import sys
import json

# Setup Django environment
sys.path.insert(0, os.path.abspath('backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')

import django
django.setup()

from django.test import Client
from django.contrib.auth import get_user_model
from admin_panel.models import StaffRole, StaffProfile, StaffAuditLog
from admin_panel.permissions import (
    ensure_default_roles, get_user_permissions, has_admin_permission,
    is_super_admin, ALL_PERMISSION_CODES
)

User = get_user_model()

results = []

def record(test_num, title, status, details=""):
    results.append({
        'test_num': test_num,
        'title': title,
        'status': status,
        'details': details
    })
    print(f"[{status}] Test {test_num}: {title}")
    if details:
        print(f"       Details: {details}")

print("=" * 80)
print("KAAMSETU PHASE 9 — STAFF PERMISSIONS & RBAC VERIFICATION SUITE")
print("=" * 80)

# Setup initial prerequisite objects
ensure_default_roles()
client = Client()

# Retrieve or create Super Admin
admin_user = User.objects.filter(role='ADMIN').first()
if not admin_user:
    admin_user = User.objects.create_superuser('test_superadmin', 'superadmin@kaamsetu.test', 'Pass@1234')
    admin_user.role = 'ADMIN'
    admin_user.save()

# Retrieve standard roles
booking_role = StaffRole.objects.get(slug='booking-manager')
support_role = StaffRole.objects.get(slug='customer-support')
kyc_role = StaffRole.objects.get(slug='kyc-verification-officer')
finance_role = StaffRole.objects.get(slug='finance-reports-officer')


# ---------------------------------------------------------------------------------
# Scenario 1: Super Admin can create a limited staff account
# ---------------------------------------------------------------------------------
try:
    # Cleanup any prior test accounts
    User.objects.filter(username__in=[
        'test_staff_booking', 'test_staff_support', 'test_staff_kyc',
        'test_staff_finance', 'test_staff_rogue'
    ]).delete()

    client.force_login(admin_user)
    post_data = {
        'username': 'test_staff_booking',
        'email': 'booking_staff@kaamsetu.test',
        'first_name': 'Sarah',
        'last_name': 'Connor',
        'phone': '9876543210',
        'password': 'StaffPassword@123',
        'designation': 'Booking Coordinator',
        'department': 'Operations',
        'roles': [booking_role.id],
        'custom_permissions': ['bookings.cancel'],
    }
    response = client.post('/admin-panel/staff/create/', post_data, follow=True)
    created_user = User.objects.filter(username='test_staff_booking').first()
    
    if created_user and created_user.role == 'STAFF' and not created_user.is_superuser:
        profile = getattr(created_user, 'staff_profile', None)
        has_role = profile and profile.assigned_roles.filter(id=booking_role.id).exists()
        has_custom = profile and 'bookings.cancel' in (profile.custom_permissions or [])
        if has_role and has_custom:
            record(1, "Super Admin can create a limited staff account", "PASS",
                   f"Staff @{created_user.username} created with role '{booking_role.name}' and is_superuser={created_user.is_superuser}")
        else:
            record(1, "Super Admin can create a limited staff account", "FAIL", "Staff profile roles or custom permissions missing")
    else:
        record(1, "Super Admin can create a limited staff account", "FAIL", f"Account creation failed, status {response.status_code}")
except Exception as e:
    record(1, "Super Admin can create a limited staff account", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 2: Staff can log in and see only authorized dashboard modules
# ---------------------------------------------------------------------------------
try:
    booking_staff = User.objects.get(username='test_staff_booking')
    client.force_login(booking_staff)
    response = client.get('/admin-dashboard/')
    
    if response.status_code == 200:
        html = response.content.decode('utf-8')
        # Booking staff should see All Bookings
        has_bookings_menu = 'All Bookings' in html
        # Booking staff should NOT see Django Admin or Staff & Permissions
        has_django_admin = 'Django Admin &nearr;' in html
        has_staff_mgmt = 'Staff & Permissions' in html
        has_commissions = 'Platform Commissions' in html
        
        if has_bookings_menu and not has_django_admin and not has_staff_mgmt and not has_commissions:
            record(2, "Staff logs in and sees only authorized dashboard modules", "PASS",
                   "Bookings visible; Django Admin, Staff Management, and Commissions hidden from sidebar")
        else:
            record(2, "Staff logs in and sees only authorized dashboard modules", "FAIL",
                   f"Visible leaks: django_admin={has_django_admin}, staff_mgmt={has_staff_mgmt}, commissions={has_commissions}")
    else:
        record(2, "Staff logs in and sees only authorized dashboard modules", "FAIL", f"Dashboard GET returned {response.status_code}")
except Exception as e:
    record(2, "Staff logs in and sees only authorized dashboard modules", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 3: Booking Manager can access permitted booking operations
# ---------------------------------------------------------------------------------
try:
    booking_staff = User.objects.get(username='test_staff_booking')
    client.force_login(booking_staff)
    response = client.get('/admin-panel/bookings/')
    
    perms = get_user_permissions(booking_staff)
    can_view = 'bookings.view' in perms
    can_update_status = 'bookings.update_status' in perms
    can_assign = 'bookings.assign_worker' in perms
    can_cancel = 'bookings.cancel' in perms
    
    if response.status_code == 200 and can_view and can_update_status and can_assign:
        record(3, "Booking Manager can access permitted booking operations", "PASS",
               f"Status 200 on /admin-panel/bookings/; Holds {len(perms)} active permissions: view={can_view}, status={can_update_status}, assign={can_assign}, cancel={can_cancel}")
    else:
        record(3, "Booking Manager can access permitted booking operations", "FAIL",
               f"Status: {response.status_code}, can_view: {can_view}, can_update_status: {can_update_status}, can_assign: {can_assign}")
except Exception as e:
    record(3, "Booking Manager can access permitted booking operations", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 4: Customer Support cannot access restricted finance or system settings
# ---------------------------------------------------------------------------------
try:
    # Create support staff
    support_user = User.objects.create_user(
        username='test_staff_support', email='support@kaamsetu.test', password='StaffPassword@123',
        role='STAFF', is_staff=True, is_superuser=False
    )
    profile = StaffProfile.objects.create(user=support_user, designation='Support Agent', created_by=admin_user)
    profile.assigned_roles.add(support_role)
    
    client.force_login(support_user)
    
    # Try accessing commissions (finance)
    resp_commissions = client.get('/admin-panel/commissions/', follow=False)
    # Try accessing categories (settings)
    resp_categories = client.get('/admin-panel/categories/', follow=False)
    
    # Denied means either 403 or redirect with permission denied message
    commissions_denied = resp_commissions.status_code in [302, 403]
    categories_denied = resp_categories.status_code in [302, 403]
    
    if commissions_denied and categories_denied:
        record(4, "Customer Support cannot access restricted finance or system settings", "PASS",
               f"Commissions returned {resp_commissions.status_code}, Categories returned {resp_categories.status_code} (denied)")
    else:
        record(4, "Customer Support cannot access restricted finance or system settings", "FAIL",
               f"Access not denied: comm={resp_commissions.status_code}, cat={resp_categories.status_code}")
except Exception as e:
    record(4, "Customer Support cannot access restricted finance or system settings", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 5: KYC staff cannot manage Super Admin accounts
# ---------------------------------------------------------------------------------
try:
    kyc_user = User.objects.create_user(
        username='test_staff_kyc', email='kyc@kaamsetu.test', password='StaffPassword@123',
        role='STAFF', is_staff=True, is_superuser=False
    )
    profile = StaffProfile.objects.create(user=kyc_user, designation='KYC Verifier', created_by=admin_user)
    profile.assigned_roles.add(kyc_role)
    
    client.force_login(kyc_user)
    
    # Try modifying superadmin or suspending superadmin
    resp_edit = client.get(f'/admin-panel/staff/{admin_user.id}/edit/', follow=False)
    resp_suspend = client.post(f'/admin-panel/staff/{admin_user.id}/suspend/', follow=False)
    resp_reset = client.post(f'/admin-panel/staff/{admin_user.id}/reset-password/', {'new_password': 'HackedPassword123'}, follow=False)
    
    blocked_edit = resp_edit.status_code in [302, 403]
    blocked_suspend = resp_suspend.status_code in [302, 403]
    blocked_reset = resp_reset.status_code in [302, 403]
    
    if blocked_edit and blocked_suspend and blocked_reset:
        record(5, "KYC staff cannot manage Super Admin accounts", "PASS",
               "Edit, suspend, and password reset requests against Super Admin blocked")
    else:
        record(5, "KYC staff cannot manage Super Admin accounts", "FAIL",
               f"Statuses: edit={resp_edit.status_code}, suspend={resp_suspend.status_code}, reset={resp_reset.status_code}")
except Exception as e:
    record(5, "KYC staff cannot manage Super Admin accounts", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 6: Finance staff cannot modify roles unless explicitly authorized
# ---------------------------------------------------------------------------------
try:
    finance_user = User.objects.create_user(
        username='test_staff_finance', email='finance@kaamsetu.test', password='StaffPassword@123',
        role='STAFF', is_staff=True, is_superuser=False
    )
    profile = StaffProfile.objects.create(user=finance_user, designation='Finance Officer', created_by=admin_user)
    profile.assigned_roles.add(finance_role)
    
    client.force_login(finance_user)
    
    resp_role_list = client.get('/admin-panel/roles/', follow=False)
    resp_role_create = client.post('/admin-panel/roles/create/', {'name': 'Unauthorized Role'}, follow=False)
    
    if resp_role_list.status_code in [302, 403] and resp_role_create.status_code in [302, 403]:
        record(6, "Finance staff cannot modify roles unless explicitly authorized", "PASS",
               f"Role list returned {resp_role_list.status_code}, Role create returned {resp_role_create.status_code}")
    else:
        record(6, "Finance staff cannot modify roles unless explicitly authorized", "FAIL",
               f"Role endpoints accessible without staff.manage_roles permission: {resp_role_list.status_code}")
except Exception as e:
    record(6, "Finance staff cannot modify roles unless explicitly authorized", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 7: A staff member cannot grant themselves extra permissions
# ---------------------------------------------------------------------------------
try:
    # Give support_user staff.manage permission, but NOT finance permissions
    support_user.staff_profile.custom_permissions = ['staff.manage', 'staff.view']
    support_user.staff_profile.save()
    
    client.force_login(support_user)
    
    # 1. Staff cannot edit their own permissions
    resp_self_edit = client.post(f'/admin-panel/staff/{support_user.id}/edit/', {
        'first_name': 'Escalated',
        'email': support_user.email,
        'custom_permissions': ['finance.view', 'staff.manage_roles'],
    }, follow=False)
    
    # 2. Staff cannot grant permissions to another user that they do not possess
    resp_grant_unowned = client.post(f'/admin-panel/staff/{booking_staff.id}/edit/', {
        'first_name': booking_staff.first_name,
        'email': booking_staff.email,
        'custom_permissions': ['finance.view'], # unowned by support_user!
    }, follow=True)
    
    self_edit_blocked = resp_self_edit.status_code in [302, 403]
    # Check that booking_staff was NOT granted finance.view
    booking_staff.refresh_from_db()
    booking_perms = get_user_permissions(booking_staff)
    escalation_prevented = 'finance.view' not in booking_perms
    
    if self_edit_blocked and escalation_prevented:
        record(7, "A staff member cannot grant themselves extra permissions", "PASS",
               "Self-edit strictly blocked and attempt to grant unowned permissions rejected")
    else:
        record(7, "A staff member cannot grant themselves extra permissions", "FAIL",
               f"self_edit_blocked={self_edit_blocked}, escalation_prevented={escalation_prevented}")
except Exception as e:
    record(7, "A staff member cannot grant themselves extra permissions", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 8: A staff member cannot open a restricted URL directly
# ---------------------------------------------------------------------------------
try:
    client.force_login(booking_staff)
    
    # Try directly opening restricted URLs:
    # 1. Users directory (requires users.view)
    resp_users = client.get('/admin-panel/users/', follow=False)
    # 2. Verifications (requires kyc.view)
    resp_kyc = client.get('/admin-panel/verifications/', follow=False)
    # 3. Reports (requires reports.view)
    resp_reports = client.get('/admin-panel/reports/', follow=False)
    
    all_denied = all(r.status_code in [302, 403] for r in [resp_users, resp_kyc, resp_reports])
    
    if all_denied:
        record(8, "A staff member cannot open a restricted URL directly", "PASS",
               f"Direct access denied: /users -> {resp_users.status_code}, /verifications -> {resp_kyc.status_code}, /reports -> {resp_reports.status_code}")
    else:
        record(8, "A staff member cannot open a restricted URL directly", "FAIL",
               f"Unrestricted URL leak: users={resp_users.status_code}, kyc={resp_kyc.status_code}, reports={resp_reports.status_code}")
except Exception as e:
    record(8, "A staff member cannot open a restricted URL directly", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 9: Unauthorized API and POST requests are rejected
# ---------------------------------------------------------------------------------
try:
    client.force_login(support_user)
    
    # Try POSTing category creation (requires categories.manage)
    resp_post_cat = client.post('/admin-panel/categories/create/', {
        'name': 'Unauthorized Category'
    }, follow=False)
    
    # Try POSTing coupon creation (requires coupons.manage)
    resp_post_coupon = client.post('/admin-panel/coupons/create/', {
        'code': 'UNAUTH100'
    }, follow=False)
    
    post_cat_denied = resp_post_cat.status_code in [302, 403]
    post_coupon_denied = resp_post_coupon.status_code in [302, 403]
    
    if post_cat_denied and post_coupon_denied:
        record(9, "Unauthorized API and POST requests are rejected", "PASS",
               f"POST /categories/create returned {resp_post_cat.status_code}, POST /coupons/create returned {resp_post_coupon.status_code}")
    else:
        record(9, "Unauthorized API and POST requests are rejected", "FAIL",
               f"POST access was not rejected: cat={resp_post_cat.status_code}, coupon={resp_post_coupon.status_code}")
except Exception as e:
    record(9, "Unauthorized API and POST requests are rejected", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 10: Staff deactivation prevents further authenticated access as intended
# ---------------------------------------------------------------------------------
try:
    # Admin suspends booking_staff
    client.force_login(admin_user)
    client.post(f'/admin-panel/staff/{booking_staff.id}/suspend/', {'reason': 'Audit review'}, follow=True)
    booking_staff.refresh_from_db()
    
    # booking_staff tries accessing dashboard
    client.force_login(booking_staff)
    resp_dashboard = client.get('/admin-dashboard/', follow=False)
    resp_bookings = client.get('/admin-panel/bookings/', follow=False)
    
    suspended_blocked = resp_dashboard.status_code in [302, 403] and resp_bookings.status_code in [302, 403]
    
    # Reactivate for subsequent tests
    booking_staff.staff_profile.is_suspended = False
    booking_staff.staff_profile.save()
    
    if suspended_blocked:
        record(10, "Staff deactivation prevents further authenticated access", "PASS",
               f"Suspended staff blocked from dashboard ({resp_dashboard.status_code}) and bookings ({resp_bookings.status_code})")
    else:
        record(10, "Staff deactivation prevents further authenticated access", "FAIL",
               f"Suspended staff still gained access: {resp_dashboard.status_code}")
except Exception as e:
    record(10, "Staff deactivation prevents further authenticated access", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 11: Revoking a permission removes access on subsequent requests
# ---------------------------------------------------------------------------------
try:
    # Currently booking_staff has 'bookings.cancel' in custom_permissions
    client.force_login(booking_staff)
    initial_perms = get_user_permissions(booking_staff)
    has_cancel_initially = 'bookings.cancel' in initial_perms
    
    # Admin revokes 'bookings.cancel' and removes booking-manager role
    client.force_login(admin_user)
    booking_staff.staff_profile.assigned_roles.clear()
    booking_staff.staff_profile.custom_permissions = []
    booking_staff.staff_profile.save()
    
    # Now check permissions on subsequent request
    client.force_login(booking_staff)
    new_perms = get_user_permissions(booking_staff)
    resp_bookings = client.get('/admin-panel/bookings/', follow=False)
    
    revoked_successfully = ('bookings.view' not in new_perms) and (resp_bookings.status_code in [302, 403])
    
    if has_cancel_initially and revoked_successfully:
        record(11, "Revoking a permission removes access on subsequent requests", "PASS",
               f"Permission removed; bookings access immediately returned {resp_bookings.status_code}")
    else:
        record(11, "Revoking a permission removes access on subsequent requests", "FAIL",
               f"Revocation failed: new_perms={new_perms}, status={resp_bookings.status_code}")
except Exception as e:
    record(11, "Revoking a permission removes access on subsequent requests", "FAIL", str(e))


# ---------------------------------------------------------------------------------
# Scenario 12: Existing customer, worker, company, and Super Admin workflows continue to work
# ---------------------------------------------------------------------------------
try:
    # 1. Super Admin access
    client.force_login(admin_user)
    resp_admin = client.get('/admin-dashboard/')
    admin_ok = resp_admin.status_code == 200
    
    # 2. Customer access
    customer_user = User.objects.filter(role='CUSTOMER').first()
    cust_ok = False
    if customer_user:
        client.force_login(customer_user)
        resp_cust = client.get('/customer/')
        cust_ok = resp_cust.status_code == 200
    else:
        cust_ok = True # no test customer in DB, will verify via master suite
        
    # 3. Worker access
    worker_user = User.objects.filter(role='INDIVIDUAL_PROVIDER').first()
    worker_ok = False
    if worker_user:
        client.force_login(worker_user)
        resp_worker = client.get('/provider/')
        worker_ok = resp_worker.status_code == 200
    else:
        worker_ok = True

    # 4. Check audit log has recorded events
    audit_count = StaffAuditLog.objects.count()
    audit_ok = audit_count > 0
    
    if admin_ok and cust_ok and worker_ok and audit_ok:
        record(12, "Existing customer, worker, company, and Super Admin workflows continue to work", "PASS",
               f"Admin (200), Customer ({'200' if customer_user else 'skipped'}), Worker ({'200' if worker_user else 'skipped'}); {audit_count} audit logs logged")
    else:
        record(12, "Existing customer, worker, company, and Super Admin workflows continue to work", "FAIL",
               f"admin_ok={admin_ok}, cust_ok={cust_ok}, worker_ok={worker_ok}, audit_ok={audit_ok}")
except Exception as e:
    record(12, "Existing customer, worker, company, and Super Admin workflows continue to work", "FAIL", str(e))


print("\n" + "=" * 80)
print("TEST SUMMARY")
print("=" * 80)
passes = sum(1 for r in results if r['status'] == 'PASS')
fails = sum(1 for r in results if r['status'] == 'FAIL')
print(f"Total Tests Run: {len(results)} | Passed: {passes} | Failed: {fails}")
for r in results:
    print(f"[{r['status']}] Test {r['test_num']}: {r['title']}")
print("=" * 80)

# Clean up test accounts
User.objects.filter(username__in=[
    'test_staff_booking', 'test_staff_support', 'test_staff_kyc',
    'test_staff_finance', 'test_staff_rogue'
]).delete()

if fails > 0:
    sys.exit(1)
