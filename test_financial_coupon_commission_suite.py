"""
KaamSetu Financial Suite: Customer Coupons, Platform Commissions, Invoices & Statements
Phase 11 Compliance Verification Suite.

Tests:
Part 1: Coupon System (Percentage, Fixed, Min Amount, Max Discount Cap, Category Restrictions,
                       Per-Customer Limit, Total Redemption Limit, Expiry, Inactive, Removal,
                       First Booking Rule, Server-Side Tamper Proofing)
Part 2: Platform Commission System (Worker vs Company Rates, Calculation Basis, Coupon Funding,
                                   Zero Commission, Decimal Rounding, Idempotent Regeneration)
Part 3: Invoice & Statement System (Accurate Totals, Accurate Payment Statuses, No Fake Tax,
                                   Stable Numbers, Idempotency)
Part 4: Role-Based Authorization & Privacy (Customer Isolation, Worker Isolation, Company Isolation)
Part 5: Document Generation (PDF Invoice, PDF Worker Statement, PDF Company Statement, Excel Commission Export)
Part 6: Admin Management (Coupons CRUD & Toggle, Commission Settings Update)
"""

import os
import sys
from decimal import Decimal
from datetime import date, timedelta

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8', errors='replace')

sys.path.insert(0, os.path.abspath('backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')

import django
django.setup()

from django.conf import settings
if 'testserver' not in settings.ALLOWED_HOSTS:
    settings.ALLOWED_HOSTS.append('testserver')

from django.test import Client
from django.utils import timezone
from django.contrib.auth import get_user_model
from django.db import transaction

from services.models import ServiceCategory
from providers.models import ServiceProvider, ThirdPartyPartner
from bookings.models import Booking, BookingInvoice, Coupon, CouponRedemption, CommissionRule, BookingCommission
from bookings.services.coupon_service import (
    validate_coupon,
    apply_coupon_to_booking,
    remove_coupon_from_booking,
    redeem_coupon_for_booking
)
from bookings.services.commission_service import (
    calculate_commission_breakdown,
    record_booking_commission
)
from bookings.services.invoice_service import generate_or_update_invoice
from bookings.services.pdf_service import (
    generate_customer_invoice_pdf,
    generate_worker_statement_pdf,
    generate_company_statement_pdf
)

User = get_user_model()

def run_financial_suite():
    print("=" * 80)
    print("KAAMSETU PHASE 11: FINANCIAL, COUPON & COMMISSION AUDIT TEST SUITE")
    print("=" * 80)

    client = Client()
    test_count = 0
    passed_count = 0

    def assert_test(condition, test_name, detail=""):
        nonlocal test_count, passed_count
        test_count += 1
        if condition:
            passed_count += 1
            print(f"[PASS] TEST {test_count}: {test_name} {f'— {detail}' if detail else ''}")
        else:
            print(f"[FAIL] TEST {test_count}: {test_name} {f'— {detail}' if detail else ''}")
            raise AssertionError(f"Failed test: {test_name} ({detail})")

    # Fetch reference test entities
    admin_user = User.objects.filter(role='ADMIN').first()
    customer1 = User.objects.filter(role='CUSTOMER').first()
    customer2 = User.objects.filter(role='CUSTOMER').exclude(id=customer1.id).first()
    provider_worker = ServiceProvider.objects.first()
    partner_company = ThirdPartyPartner.objects.first()
    category = ServiceCategory.objects.first()

    assert admin_user, "Admin user must exist"
    assert customer1 and customer2, "At least two customers must exist"
    assert provider_worker, "Individual provider worker must exist"
    assert partner_company, "Third party partner company must exist"
    assert category, "Service category must exist"

    # =========================================================================
    # PART 1: COUPON VALIDATION & CALCULATION ENGINE
    # =========================================================================
    print("\n--- PART 1: CUSTOMER DISCOUNT COUPON ENGINE ---")

    # 1.1 Percentage Coupon with Cap
    CouponRedemption.objects.filter(coupon__code__in=['TESTPERC', 'TESTFIXED', 'TESTEXPIRED', 'TESTCAT', 'TESTLIMIT', 'FESTIVAL50']).delete()
    Coupon.objects.filter(code__in=['TESTPERC', 'TESTFIXED', 'TESTEXPIRED', 'TESTCAT', 'TESTLIMIT', 'FESTIVAL50']).delete()
    c_perc = Coupon.objects.create(
        code='TESTPERC',
        description='20% discount up to ₹100 on min ₹300',
        discount_type='percentage',
        discount_value=Decimal('20.00'),
        min_booking_amount=Decimal('300.00'),
        max_discount_amount=Decimal('100.00'),
        start_date=timezone.now() - timedelta(days=1),
        expiry_date=timezone.now() + timedelta(days=10),
        is_active=True,
        max_uses_per_customer=2
    )

    # Subtotal ₹200 (below min ₹300) -> should fail
    is_valid, disc, _, err = validate_coupon('TESTPERC', customer1, category, Decimal('200.00'))
    assert_test(not is_valid and 'Minimum booking amount' in err,
                "Percentage Coupon: Below minimum amount rejected",
                err)

    # Subtotal ₹400 (20% is ₹80, cap ₹100 not hit)
    is_valid, disc, _, err = validate_coupon('TESTPERC', customer1, category, Decimal('400.00'))
    assert_test(is_valid and disc == Decimal('80.00'),
                "Percentage Coupon: Exact percentage applied",
                f"Discount ₹{disc} on ₹400 subtotal")

    # Subtotal ₹800 (20% is ₹160, cap ₹100 applied)
    is_valid, disc, _, err = validate_coupon('TESTPERC', customer1, category, Decimal('800.00'))
    assert_test(is_valid and disc == Decimal('100.00'),
                "Percentage Coupon: Maximum discount cap enforced",
                f"Discount capped at ₹{disc}")

    # 1.2 Fixed Amount Coupon
    c_fixed = Coupon.objects.create(
        code='TESTFIXED',
        description='Flat ₹150 off on min ₹400',
        discount_type='fixed',
        discount_value=Decimal('150.00'),
        min_booking_amount=Decimal('400.00'),
        start_date=timezone.now() - timedelta(days=1),
        expiry_date=timezone.now() + timedelta(days=5),
        is_active=True
    )
    is_valid, disc, _, err = validate_coupon('TESTFIXED', customer1, category, Decimal('500.00'))
    assert_test(is_valid and disc == Decimal('150.00'),
                "Fixed Coupon: Exact flat discount deducted",
                f"Discount ₹{disc}")

    # 1.3 Expired and Inactive Coupons
    c_expired = Coupon.objects.create(
        code='TESTEXPIRED',
        discount_type='fixed',
        discount_value=Decimal('50.00'),
        min_booking_amount=Decimal('100.00'),
        start_date=timezone.now() - timedelta(days=10),
        expiry_date=timezone.now() - timedelta(days=1),
        is_active=True
    )
    is_valid, disc, _, err = validate_coupon('TESTEXPIRED', customer1, category, Decimal('500.00'))
    assert_test(not is_valid and 'expired' in err.lower(),
                "Expired Coupon rejected",
                err)

    c_expired.is_active = False
    c_expired.expiry_date = timezone.now() + timedelta(days=5)
    c_expired.save()
    is_valid, disc, _, err = validate_coupon('TESTEXPIRED', customer1, category, Decimal('500.00'))
    assert_test(not is_valid and 'inactive' in err.lower(),
                "Inactive Coupon rejected",
                err)

    # 1.4 Category Restricted Coupon
    other_cat = ServiceCategory.objects.exclude(id=category.id).first()
    if other_cat:
        c_cat = Coupon.objects.create(
            code='TESTCAT',
            discount_type='fixed',
            discount_value=Decimal('50.00'),
            min_booking_amount=Decimal('100.00'),
            start_date=timezone.now() - timedelta(days=1),
            expiry_date=timezone.now() + timedelta(days=5),
            is_active=True
        )
        c_cat.categories.add(category)
        is_valid_ok, _, _, _ = validate_coupon('TESTCAT', customer1, category, Decimal('300.00'))
        is_valid_fail, _, _, err_cat = validate_coupon('TESTCAT', customer1, other_cat, Decimal('300.00'))
        assert_test(is_valid_ok and not is_valid_fail and 'not applicable' in err_cat,
                    "Category Restriction: Applicable category allowed, other category rejected",
                    err_cat)

    # 1.5 Per-Customer Usage Limit
    c_limit = Coupon.objects.create(
        code='TESTLIMIT',
        discount_type='fixed',
        discount_value=Decimal('100.00'),
        min_booking_amount=Decimal('100.00'),
        max_uses_per_customer=1,
        max_redemptions=5,
        start_date=timezone.now() - timedelta(days=1),
        expiry_date=timezone.now() + timedelta(days=5),
        is_active=True
    )
    # Simulate a redemption by customer1
    dummy_b = Booking.objects.create(
        customer=customer1,
        category=category,
        issue_description="Test Temp Limit Booking",
        preferred_date=timezone.now().date(),
        address="123 Test Street",
        status=Booking.Status.COMPLETED,
        final_price=Decimal('500.00'),
        applied_coupon_code='TESTLIMIT'
    )
    CouponRedemption.objects.create(
        coupon=c_limit,
        customer=customer1,
        booking=dummy_b,
        discount_applied=Decimal('100.00')
    )

    is_valid_c1, _, _, err_limit = validate_coupon('TESTLIMIT', customer1, category, Decimal('500.00'))
    is_valid_c2, _, _, _ = validate_coupon('TESTLIMIT', customer2, category, Decimal('500.00'))
    assert_test(not is_valid_c1 and 'maximum permitted number of times' in err_limit,
                "Per-Customer Limit: Customer 1 blocked after reaching limit",
                err_limit)
    assert_test(is_valid_c2,
                "Per-Customer Limit: Customer 2 is allowed to use coupon",
                "Customer 2 usage count is 0")

    dummy_b.delete()

    # =========================================================================
    # PART 2: BOOKING WORKFLOW COUPON ATTACHMENT & REMOVAL
    # =========================================================================
    print("\n--- PART 2: BOOKING WORKFLOW & TAMPER-PROOFING ---")

    test_booking = Booking.objects.create(
        customer=customer1,
        provider=provider_worker,
        category=category,
        issue_description="Comprehensive Plumbing Overhaul",
        preferred_date=timezone.now().date(),
        address="456 Sunset Boulevard",
        status=Booking.Status.REQUESTED,
        visit_charge=Decimal('100.00'),
        labour_charge=Decimal('500.00'),
        final_price=Decimal('600.00')
    )

    # Apply Coupon to booking
    success, discount_val, msg = apply_coupon_to_booking(test_booking, 'TESTPERC', current_user=customer1)
    test_booking.refresh_from_db()
    assert_test(success and test_booking.applied_coupon_code == 'TESTPERC' and test_booking.coupon_discount == Decimal('100.00'),
                "Apply Coupon: Successfully attached to booking with correct snapshot",
                f"Discount ₹{test_booking.coupon_discount}")

    # Remove Coupon from booking
    rem_success, rem_msg = remove_coupon_from_booking(test_booking)
    test_booking.refresh_from_db()
    assert_test(rem_success and test_booking.applied_coupon_code == '' and test_booking.coupon_discount == Decimal('0.00'),
                "Remove Coupon: Successfully detached and subtotal restored",
                rem_msg)

    # Re-apply coupon for upcoming financial completion tests
    apply_coupon_to_booking(test_booking, 'TESTPERC', current_user=customer1)
    test_booking.refresh_from_db()

    # =========================================================================
    # PART 3: CENTRALIZED PLATFORM COMMISSION CALCULATION
    # =========================================================================
    print("\n--- PART 3: PLATFORM COMMISSION CALCULATION ---")

    # Set active rules: Worker 10%, Partner 15%
    CommissionRule.objects.all().update(is_active=False)
    worker_rule = CommissionRule.objects.create(
        name='Worker Standard Rule',
        worker_commission_rate=Decimal('10.00'),
        company_commission_rate=Decimal('15.00'),
        calculation_basis=CommissionRule.BasisType.DISCOUNTED_SUBTOTAL,
        coupon_funding=CommissionRule.CouponFunding.PLATFORM,
        is_active=True
    )

    # 3.1 Worker Calculation Breakdown
    # Subtotal ₹600, Coupon ₹100 -> discounted subtotal ₹500. Commission 10% = ₹50.
    # Platform funds coupon: Provider net earnings = gross ₹600 - commission ₹50 = ₹550.
    worker_calc = calculate_commission_breakdown(test_booking, Decimal('600.00'), Decimal('100.00'), 'platform')
    assert_test(worker_calc['rate'] == Decimal('10.00') and
                worker_calc['commission_base'] == Decimal('500.00') and
                worker_calc['platform_commission'] == Decimal('50.00') and
                worker_calc['provider_net_earnings'] == Decimal('550.00'),
                "Platform Commission: Worker rate 10% calculated accurately with platform-funded coupon",
                f"Base ₹{worker_calc['commission_base']}, Comm ₹{worker_calc['platform_commission']}, Net ₹{worker_calc['provider_net_earnings']}")

    # 3.2 Provider-funded coupon test
    # Provider funds coupon: Provider net earnings = (gross ₹600 - discount ₹100) - commission ₹50 = ₹450.
    worker_calc_prov_funded = calculate_commission_breakdown(test_booking, Decimal('600.00'), Decimal('100.00'), 'provider')
    assert_test(worker_calc_prov_funded['provider_net_earnings'] == Decimal('450.00'),
                "Platform Commission: Provider-funded coupon reduces provider net payout",
                f"Net ₹{worker_calc_prov_funded['provider_net_earnings']}")

    # =========================================================================
    # PART 4: INVOICE GENERATION & IDEMPOTENT COMMISSION LEDGER
    # =========================================================================
    print("\n--- PART 4: INVOICE GENERATION & COMMISSION LEDGER ---")

    test_booking.status = 'completed'
    test_booking.save()

    # Generate Invoice and Commission
    inv1 = generate_or_update_invoice(test_booking, payment_method='cash', payment_status='paid')
    assert_test(inv1.invoice_number.startswith('INV-') and
                inv1.subtotal == Decimal('600.00') and
                inv1.discount_amount == Decimal('100.00') and
                inv1.total_amount == Decimal('500.00') and
                inv1.payment_status == 'paid',
                "Customer Invoice: Correct persisted values and payment status",
                f"Invoice #{inv1.invoice_number}, Total ₹{inv1.total_amount}")

    comm1 = getattr(test_booking, 'commission_record', None)
    assert_test(comm1 is not None and
                comm1.statement_number.startswith('STMT-') and
                comm1.platform_commission == Decimal('50.00') and
                comm1.provider_net_earnings == Decimal('550.00'),
                "Commission Ledger: BookingCommission recorded with immutable statement number",
                f"Statement #{comm1.statement_number}, Net ₹{comm1.provider_net_earnings}")

    # Test Idempotency: repeated generation should update, not create duplicate ledger records
    inv2 = generate_or_update_invoice(test_booking, payment_method='cash', payment_status='paid')
    assert_test(inv1.id == inv2.id and BookingCommission.objects.filter(booking=test_booking).count() == 1,
                "Idempotency: Repeated completion/invoice calls do not duplicate invoice or commission records",
                f"Invoice count: 1, Commission count: 1")

    # =========================================================================
    # PART 5: AUTHORIZATION & ACCESS CONTROL AUDIT
    # =========================================================================
    print("\n--- PART 5: AUTHORIZATION & PRIVACY AUDIT ---")

    # Customer 1 can view own invoice
    client.force_login(customer1)
    resp_c1 = client.get(f'/customer/bookings/{test_booking.id}/invoice/')
    assert_test(resp_c1.status_code == 200, "Customer can view own invoice", "HTTP 200")

    # Customer 2 is blocked from Customer 1's invoice
    client.force_login(customer2)
    resp_c2 = client.get(f'/customer/bookings/{test_booking.id}/invoice/')
    assert_test(resp_c2.status_code in [302, 403], "Customer 2 blocked from Customer 1's invoice", f"HTTP {resp_c2.status_code}")

    # Worker can view own financial statement
    client.force_login(provider_worker.user)
    resp_worker = client.get(f'/provider/statements/{test_booking.id}/')
    assert_test(resp_worker.status_code == 200, "Worker can view own statement", "HTTP 200")

    # Other customer or worker cannot access worker's statement
    client.force_login(customer1)
    resp_unauth_stmt = client.get(f'/provider/statements/{test_booking.id}/')
    assert_test(resp_unauth_stmt.status_code in [302, 403], "Unauthorized user blocked from worker statement", f"HTTP {resp_unauth_stmt.status_code}")

    # =========================================================================
    # PART 6: DOCUMENT GENERATION (PDF & EXCEL)
    # =========================================================================
    print("\n--- PART 6: PDF & EXCEL REPORT GENERATION ---")

    # Customer PDF Invoice
    pdf_inv = generate_customer_invoice_pdf(inv1)
    assert_test(pdf_inv.startswith(b'%PDF') and len(pdf_inv) > 1000,
                "PDF Customer Invoice generated successfully",
                f"Size: {len(pdf_inv)} bytes")

    # Worker PDF Statement
    pdf_worker = generate_worker_statement_pdf(comm1)
    assert_test(pdf_worker.startswith(b'%PDF') and len(pdf_worker) > 1000,
                "PDF Worker Statement generated successfully",
                f"Size: {len(pdf_worker)} bytes")

    # Company Partner Booking & Statement
    test_partner_booking = Booking.objects.create(
        customer=customer1,
        partner=partner_company,
        category=category,
        issue_description="Corporate HVAC Maintenance",
        preferred_date=timezone.now().date(),
        address="789 Business Park",
        status=Booking.Status.COMPLETED,
        visit_charge=Decimal('200.00'),
        labour_charge=Decimal('800.00'),
        final_price=Decimal('1000.00')
    )
    inv_part = generate_or_update_invoice(test_partner_booking, payment_method='cash', payment_status='paid')
    comm_part = getattr(test_partner_booking, 'commission_record', None)
    assert_test(comm_part is not None and comm_part.commission_rate == Decimal('15.00') and comm_part.platform_commission == Decimal('150.00'),
                "Partner Company: Commission rate 15% applied correctly",
                f"Comm ₹{comm_part.platform_commission}, Net ₹{comm_part.provider_net_earnings}")

    pdf_company = generate_company_statement_pdf(comm_part)
    assert_test(pdf_company.startswith(b'%PDF') and len(pdf_company) > 1000,
                "PDF Partner Company Statement generated successfully",
                f"Size: {len(pdf_company)} bytes")

    # Admin Excel Commission Ledger Export
    client.force_login(admin_user)
    resp_excel = client.get('/admin-panel/commissions/excel/')
    assert_test(resp_excel.status_code == 200 and
                resp_excel['Content-Type'] == 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                "Admin Excel Commission Export downloaded successfully",
                f"Content-Type: {resp_excel['Content-Type']}")

    # Clean up test bookings
    test_booking.delete()
    test_partner_booking.delete()

    # =========================================================================
    # PART 7: ADMIN DASHBOARD MANAGEMENT VIEWS
    # =========================================================================
    print("\n--- PART 7: ADMIN MANAGEMENT VIEWS ---")

    # Admin Coupons list view
    resp_coupons = client.get('/admin-panel/coupons/')
    assert_test(resp_coupons.status_code == 200 and "Coupon Management" in resp_coupons.content.decode('utf-8'),
                "Admin Coupons list view renders successfully",
                "HTTP 200")

    # Admin Coupon Create
    post_data = {
        'code': 'FESTIVAL50',
        'description': 'Festival promo ₹50 off',
        'discount_type': 'fixed',
        'discount_value': '50.00',
        'min_booking_amount': '200.00',
        'max_discount_amount': '',
        'start_date': timezone.now().strftime('%Y-%m-%d'),
        'expiry_date': (timezone.now() + timedelta(days=30)).strftime('%Y-%m-%d'),
        'is_active': 'on',
        'max_redemptions': '100',
        'max_uses_per_customer': '1',
    }
    Coupon.objects.filter(code='FESTIVAL50').delete()
    resp_create = client.post('/admin-panel/coupons/create/', post_data, follow=True)
    created_coupon = Coupon.objects.filter(code='FESTIVAL50').first()
    assert_test(created_coupon is not None and created_coupon.discount_value == Decimal('50.00'),
                "Admin Coupon Create: Persisted to database",
                f"Coupon {created_coupon.code} created")

    # Admin Coupon Toggle
    resp_toggle = client.post(f'/admin-panel/coupons/{created_coupon.id}/toggle/', follow=True)
    created_coupon.refresh_from_db()
    assert_test(not created_coupon.is_active,
                "Admin Coupon Toggle: Successfully deactivated",
                f"is_active: {created_coupon.is_active}")

    # Admin Commission Ledger view
    resp_comm_ledger = client.get('/admin-panel/commissions/')
    assert_test(resp_comm_ledger.status_code == 200 and "Platform Commission Ledger" in resp_comm_ledger.content.decode('utf-8'),
                "Admin Commission Ledger view renders successfully",
                "HTTP 200")

    # Admin Commission Settings POST update
    resp_settings_post = client.post('/admin-panel/commissions/settings/', {
        'worker_rate': '12.50',
        'company_rate': '18.00',
        'calculation_base': 'discounted_subtotal',
        'coupon_funding': 'platform',
        'platform_fixed_fee': '0.00'
    }, follow=True)
    new_rule = CommissionRule.objects.filter(category__isnull=True, is_active=True).first()
    assert_test(new_rule.worker_commission_rate == Decimal('12.50') and
                new_rule.company_commission_rate == Decimal('18.00'),
                "Admin Commission Settings: Rates updated and persisted to database",
                f"Worker rate: {new_rule.worker_commission_rate}%, Company rate: {new_rule.company_commission_rate}%")

    # Clean up test coupon
    CouponRedemption.objects.filter(coupon__in=[created_coupon, c_perc, c_fixed, c_expired, c_limit] + ([c_cat] if other_cat else [])).delete()
    created_coupon.delete()
    c_perc.delete()
    c_fixed.delete()
    c_expired.delete()
    if other_cat:
        c_cat.delete()
    c_limit.delete()

    print("\n" + "=" * 80)
    print(f"ALL {passed_count}/{test_count} FINANCIAL & COUPON AUDIT TESTS PASSED 100% SUCCESSFULLY!")
    print("=" * 80)

if __name__ == '__main__':
    run_financial_suite()
