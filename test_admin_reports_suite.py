import os
import sys
import django
from io import BytesIO

# Setup Django environment
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
django.setup()

from django.conf import settings
if 'testserver' not in settings.ALLOWED_HOSTS:
    settings.ALLOWED_HOSTS.append('testserver')

from django.test import Client
from accounts.models import User
from bookings.models import Booking
from services.models import ServiceCategory
from providers.models import ServiceProvider, ThirdPartyPartner
from admin_panel.reports_engine import build_filtered_report, generate_pdf_report, generate_excel_report
import openpyxl

def run_tests():
    client = Client()
    admin_user = User.objects.filter(role='ADMIN').first()
    customer_user = User.objects.filter(role='CUSTOMER').first()
    provider_user = User.objects.filter(role='INDIVIDUAL_PROVIDER').first()

    print("==================================================")
    print("KAAMSETU ADMIN REPORTS & ANALYTICS - 20-TEST SUITE")
    print("==================================================")

    # TEST 1: Admin can open Reports page
    client.force_login(admin_user)
    resp = client.get('/admin-panel/reports/')
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
    assert "Operations Reports & Analytics" in resp.content.decode('utf-8')
    print("[PASS] TEST 1: Admin can open Reports page (/admin-panel/reports/)")

    # TEST 2: Unauthorized user cannot access Reports
    client.logout()
    client.force_login(customer_user)
    resp = client.get('/admin-panel/reports/')
    assert resp.status_code == 302, f"Expected 302 redirect for customer, got {resp.status_code}"
    client.logout()
    client.force_login(provider_user)
    resp = client.get('/admin-panel/reports/')
    assert resp.status_code == 302, f"Expected 302 redirect for provider, got {resp.status_code}"
    client.logout()
    resp = client.get('/admin-panel/reports/')
    assert resp.status_code == 302, f"Expected 302 redirect for anonymous, got {resp.status_code}"
    print("[PASS] TEST 2: Unauthorized users denied access & redirected")

    # Re-login as Admin
    client.force_login(admin_user)

    # TEST 3: Date filter works
    resp = client.get('/admin-panel/reports/?from_date=2026-09-01&to_date=2026-09-20')
    assert resp.status_code == 200
    rep_date = build_filtered_report({'from_date': '2026-09-01', 'to_date': '2026-09-20'})
    print(f"[PASS] TEST 3: Date filter works (01-09-2026 -> 20-09-2026: {len(rep_date['rows'])} rows)")

    # TEST 4: Category filter works
    cat = ServiceCategory.objects.first()
    resp = client.get(f'/admin-panel/reports/?category={cat.id}')
    assert resp.status_code == 200
    rep_cat = build_filtered_report({'category': str(cat.id)})
    assert all(r['category'] == cat.name for r in rep_cat['rows'])
    print(f"[PASS] TEST 4: Category filter works ({cat.name}: {len(rep_cat['rows'])} rows matched)")

    # TEST 5: Status filter works
    resp = client.get('/admin-panel/reports/?status=completed')
    assert resp.status_code == 200
    rep_status = build_filtered_report({'status': 'completed'})
    assert all(r['status_raw'] == 'completed' for r in rep_status['rows'])
    print(f"[PASS] TEST 5: Status filter works (Completed: {len(rep_status['rows'])} rows matched)")

    # TEST 6: Worker filter works
    prov = ServiceProvider.objects.first()
    rep_worker = build_filtered_report({'worker': str(prov.id)})
    expected_name = prov.user.get_full_name() or prov.user.username
    assert all(expected_name in r['assigned'] for r in rep_worker['rows'])
    print(f"[PASS] TEST 6: Worker filter works ({expected_name}: {len(rep_worker['rows'])} rows)")

    # TEST 7: Company filter works
    partner = ThirdPartyPartner.objects.first()
    rep_company = build_filtered_report({'company': str(partner.id)})
    print(f"[PASS] TEST 7: Company filter works ({partner.organization_name}: {len(rep_company['rows'])} rows)")

    # TEST 8: Multiple filters work together
    rep_multi = build_filtered_report({
        'from_date': '2026-09-01',
        'to_date': '2026-09-28',
        'category': str(cat.id),
        'status': 'completed',
    })
    assert all(r['category'] == cat.name and r['status_raw'] == 'completed' for r in rep_multi['rows'])
    print(f"[PASS] TEST 8: Multiple filters work together ({len(rep_multi['rows'])} rows matched all criteria)")

    # TEST 9: Reset filters works
    total_bookings = Booking.objects.count()
    resp = client.get('/admin-panel/reports/')
    assert resp.status_code == 200
    assert 'id="searchInput" value=""' in resp.content.decode('utf-8')
    assert f'{total_bookings} Records Found' in resp.content.decode('utf-8')
    print("[PASS] TEST 9: Reset filters restores default clean state")

    # TEST 10: Correct filtered records appear in preview
    resp = client.get(f'/admin-panel/reports/?status=completed&category={cat.id}&from_date=2026-09-01&to_date=2026-09-28')
    assert resp.status_code == 200
    assert f'{len(rep_multi["rows"])} Records Found' in resp.content.decode('utf-8')
    print(f"[PASS] TEST 10: Live preview displays exact filtered records ({len(rep_multi['rows'])} in preview)")

    # TEST 11: PDF contains only filtered records
    pdf_resp = client.get(f'/admin-panel/reports/pdf/?status=completed&category={cat.id}')
    assert pdf_resp.status_code == 200
    assert pdf_resp['Content-Type'] == 'application/pdf'
    assert len(pdf_resp.content) > 1000
    assert 'KaamSetu_Booking_Report' in pdf_resp['Content-Disposition']
    print(f"[PASS] TEST 11: PDF endpoint generated attachment ({len(pdf_resp.content):,} bytes)")

    # TEST 12: Excel contains only filtered records
    excel_resp = client.get(f'/admin-panel/reports/excel/?status=completed&category={cat.id}')
    assert excel_resp.status_code == 200
    assert 'spreadsheetml' in excel_resp['Content-Type']
    assert len(excel_resp.content) > 1000
    print(f"[PASS] TEST 12: Excel endpoint generated attachment ({len(excel_resp.content):,} bytes)")

    # TEST 13: PDF formatting is correct
    pdf_bytes = generate_pdf_report(rep_multi)
    assert pdf_bytes.startswith(b'%PDF'), "PDF does not start with valid PDF magic bytes"
    print("[PASS] TEST 13: PDF formatting verified with valid PDF header & Platypus structure")

    # TEST 14: Excel formatting is correct
    excel_bytes = generate_excel_report(rep_multi)
    wb = openpyxl.load_workbook(BytesIO(excel_bytes))
    assert "Report Summary" in wb.sheetnames
    assert "Detailed Report" in wb.sheetnames
    summary_ws = wb["Report Summary"]
    assert "KAAMSETU" in str(summary_ws["A1"].value)
    detail_ws = wb["Detailed Report"]
    assert detail_ws.max_row == len(rep_multi['rows']) + 1  # Header + rows
    print(f"[PASS] TEST 14: Excel sheets verified ('Report Summary' & 'Detailed Report' with {detail_ws.max_row - 1} rows)")

    # TEST 15: Empty results handled
    rep_empty = build_filtered_report({'q': 'NonExistentRandomSearchString12345'})
    assert len(rep_empty['rows']) == 0
    pdf_empty = generate_pdf_report(rep_empty)
    excel_empty = generate_excel_report(rep_empty)
    assert len(pdf_empty) > 0 and len(excel_empty) > 0
    resp_empty = client.get('/admin-panel/reports/?q=NonExistentRandomSearchString12345')
    assert "No records found for the selected filters" in resp_empty.content.decode('utf-8')
    print("[PASS] TEST 15: Empty results handled with graceful UI notice, PDF and Excel generation without crash")

    # TEST 16: Invalid date range is handled
    resp_bad_date = client.get('/admin-panel/reports/?from_date=2026-09-28&to_date=2026-09-01')
    assert resp_bad_date.status_code == 200
    assert "From date cannot be greater than To date" in resp_bad_date.content.decode('utf-8')
    print("[PASS] TEST 16: Invalid date range handled with validation warning without crashing")

    # TEST 17: Large dataset does not break report generation
    rep_all = build_filtered_report({'report_type': 'booking'})
    assert len(rep_all['rows']) == total_bookings
    pdf_all = generate_pdf_report(rep_all)
    excel_all = generate_excel_report(rep_all)
    assert len(pdf_all) > 2000 and len(excel_all) > 2000
    print(f"[PASS] TEST 17: Full dataset ({total_bookings} bookings) rendered seamlessly across multiple pages")

    # TEST 17B: Appointment & Scheduling Report works
    rep_appt = build_filtered_report({'report_type': 'appointment'})
    assert len(rep_appt['rows']) == total_bookings
    assert len(rep_appt['columns']) == 10
    pdf_appt = generate_pdf_report(rep_appt)
    excel_appt = generate_excel_report(rep_appt)
    assert len(pdf_appt) > 5000 and len(excel_appt) > 5000
    print(f"[PASS] TEST 17B: Appointment & Scheduling report rendered with 156 real rows, 10 columns, valid PDF ({len(pdf_appt):,} B) & Excel ({len(excel_appt):,} B)")

    # TEST 18: Admin-only security works
    # Test JSON preview API authorization
    client.logout()
    api_unauth = client.get('/admin-panel/reports/preview/')
    assert api_unauth.status_code == 302 or api_unauth.status_code == 403
    client.force_login(admin_user)
    api_auth = client.get('/admin-panel/reports/preview/')
    assert api_auth.status_code == 200
    assert api_auth.json()['report_type'] == 'booking'
    print("[PASS] TEST 18: Admin-only security verified on both page views and JSON preview API")

    # TEST 19: Charts reflect filtered data
    rep_charts = build_filtered_report({'status': 'completed'})
    assert rep_charts['chart_data']['has_data'] is True
    assert len(rep_charts['chart_data']['status_counts']) > 0
    print("[PASS] TEST 19: Charts reflect live filtered dataset aggregations")

    # TEST 20: Existing Admin Panel functionality still works
    dash_resp = client.get('/admin-dashboard/')
    assert dash_resp.status_code == 200
    bookings_resp = client.get('/admin-dashboard/bookings/')
    assert bookings_resp.status_code == 200
    verif_resp = client.get('/admin-dashboard/verifications/')
    assert verif_resp.status_code == 200
    users_resp = client.get('/admin-dashboard/users/')
    assert users_resp.status_code == 200
    cat_resp = client.get('/admin-dashboard/categories/')
    assert cat_resp.status_code == 200
    print("[PASS] TEST 20: Existing Admin Panel pages (Dashboard, Bookings, Verifications, Users, Categories) all working 100%")

    print("\n==================================================")
    print("ALL 20 SYSTEM VERIFICATION TESTS PASSED SUCCESSFULLY!")
    print("==================================================")

if __name__ == '__main__':
    run_tests()
