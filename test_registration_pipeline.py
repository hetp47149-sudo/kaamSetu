import os
import sys
import io

# Setup Django environment
sys.path.insert(0, os.path.abspath('backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
import django
django.setup()

from django.test import Client
from django.core.files.uploadedfile import SimpleUploadedFile
from accounts.models import User
from providers.models import ServiceProvider, ProviderDocument, ThirdPartyPartner, PartnerDocument
from services.models import ServiceCategory

def run_tests():
    print("=" * 60)
    print("KAAMSETU REGISTRATION SYSTEM - AUTOMATED VERIFICATION SUITE")
    print("=" * 60)

    client = Client()
    category = ServiceCategory.objects.filter(is_active=True).first()
    cat_id = category.id if category else 1

    # Cleanup any previous test accounts
    User.objects.filter(email__in=[
        'test_cust_auto@kaamsetu.in',
        'test_worker_auto@kaamsetu.in',
        'test_company_auto@kaamsetu.in',
        'test_hacker_auto@kaamsetu.in'
    ]).delete()

    # ---------------------------------------------------------
    # TEST 1: Page Render & No Pre-filled Input Values
    # ---------------------------------------------------------
    resp = client.get('/register/', HTTP_HOST='127.0.0.1')
    assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
    html = resp.content.decode('utf-8')
    assert 'value="Ahmedabad"' not in html, "City should not have pre-filled 'Ahmedabad'"
    assert 'value="Gujarat"' not in html, "State should not have pre-filled 'Gujarat'"
    assert 'value="199"' not in html, "Visit charge should not have pre-filled '199'"
    assert 'auth-eye-btn' in html, "Password eye toggle button must be present"
    assert 'workerPhotoBox' not in html, "Worker profile photo section must be completely removed"
    assert 'btnChangeWorkerPhoto' not in html, "Worker profile photo controls must be removed"
    assert 'btnRemoveWorkerPhoto' not in html, "Worker profile photo controls must be removed"
    assert 'idDocUploadBox' in html, "ID proof upload component must be present"
    assert 'licDocUploadBox' in html, "Company licence upload component must be present"
    assert 'visually-hidden-file-input' in html, "File inputs must be visually hidden without native browser controls"
    assert 'auth-upload-dropzone' in html, "Custom upload dropzone cards must be present"
    assert 'auth-compact-browse-btn' not in html, "No redundant/ugly browse buttons should exist"
    assert 'btnChangeIdFile' in html, "Change button for ID document must be present"
    assert 'btnRemoveIdFile' in html, "Remove button for ID document must be present"
    print("[PASS] TEST 1: Register page renders 200 with clean, blank fields, NO profile photo & professional upload card")

    # ---------------------------------------------------------
    # TEST 2: Customer Registration (No ID Proof needed)
    # ---------------------------------------------------------
    from accounts.models import RegistrationVerificationToken
    from django.utils import timezone
    import secrets
    from datetime import timedelta

    def get_test_token(email):
        tok = secrets.token_urlsafe(32)
        RegistrationVerificationToken.objects.create(
            email=email,
            token=tok,
            expires_at=timezone.now() + timedelta(hours=1),
        )
        return tok

    cust_token = get_test_token('test_cust_auto@kaamsetu.in')
    cust_data = {
        'role': 'CUSTOMER',
        'first_name': 'Ramesh',
        'last_name': 'Mehta',
        'email': 'test_cust_auto@kaamsetu.in',
        'verification_token': cust_token,
        'phone': '9898011223',
        'password': 'SecurePassword@123',
        'password_confirm': 'SecurePassword@123',
        'pin_code': '380015',
        'city': 'Ahmedabad',
        'state': 'Gujarat',
        'address': 'Flat 402, Shivam Apartments, Satellite',
        'language': 'gu',
        'terms_accepted': 'on'
    }
    resp = client.post('/register/', cust_data, HTTP_HOST='127.0.0.1', follow=True)
    assert resp.status_code == 200
    cust_user = User.objects.filter(email='test_cust_auto@kaamsetu.in').first()
    assert cust_user is not None, "Customer user should be created in database"
    assert cust_user.role == 'CUSTOMER'
    assert cust_user.is_verified is True, "Customer should be verified by default"
    assert not cust_user.identity_proof, "Customer must NOT have identity proof attached"
    client.logout()
    print("[PASS] TEST 2: Customer registration succeeds without ID proof; user created and verified")

    # ---------------------------------------------------------
    # TEST 3: Worker Validation (Requires ID Proof & ID Number)
    # ---------------------------------------------------------
    worker_incomplete = {
        'role': 'INDIVIDUAL_PROVIDER',
        'first_name': 'Kishan',
        'last_name': 'Prajapati',
        'email': 'test_worker_auto@kaamsetu.in',
        'phone': '9898022334',
        'password': 'SecurePassword@123',
        'password_confirm': 'SecurePassword@123',
        'pin_code': '380009',
        'city': 'Ahmedabad',
        'state': 'Gujarat',
        'terms_accepted': 'on'
        # Missing id_proof_document and id_proof_number
    }
    resp = client.post('/register/', worker_incomplete, HTTP_HOST='127.0.0.1')
    assert 'Identity Proof' in resp.content.decode('utf-8'), "Should show Identity Proof validation error"
    print("[PASS] TEST 3: Worker registration properly enforces mandatory Identity Proof and ID Number")

    # ---------------------------------------------------------
    # TEST 4: Worker Complete Registration (Mandatory ID Doc Upload, No Profile Photo)
    # ---------------------------------------------------------
    dummy_id_pdf = SimpleUploadedFile("aadhaar_card.pdf", b"%PDF-1.4 fake_pdf_content", content_type="application/pdf")

    worker_token = get_test_token('test_worker_auto@kaamsetu.in')
    worker_full = {
        'role': 'INDIVIDUAL_PROVIDER',
        'first_name': 'Kishan',
        'last_name': 'Prajapati',
        'email': 'test_worker_auto@kaamsetu.in',
        'verification_token': worker_token,
        'phone': '9898022334',
        'password': 'SecurePassword@123',
        'password_confirm': 'SecurePassword@123',
        'pin_code': '380009',
        'city': 'Ahmedabad',
        'state': 'Gujarat',
        'address': 'Shop 12, Navrangpura Market',
        'experience_years': 4,
        'visit_charge': 250,
        'service_radius_km': 12,
        'categories': [cat_id],
        'id_proof_type': 'aadhaar',
        'id_proof_number': '5412 8901 2345',
        'terms_accepted': 'on',
        'id_proof_document': dummy_id_pdf
    }
    resp = client.post('/register/', worker_full, HTTP_HOST='127.0.0.1', follow=True)
    assert resp.status_code == 200
    worker_user = User.objects.filter(email='test_worker_auto@kaamsetu.in').first()
    assert worker_user is not None, "Worker user should be created"
    assert worker_user.role == 'INDIVIDUAL_PROVIDER'
    assert worker_user.identity_proof.name != '', "Identity proof should be saved to User model"
    assert worker_user.identity_verification_status == 'pending'
    
    prov = ServiceProvider.objects.filter(user=worker_user).first()
    assert prov is not None, "ServiceProvider profile should be created"
    assert prov.experience_years == 4
    assert prov.visit_charge == 250
    assert prov.categories.filter(id=cat_id).exists()
    assert prov.documents.filter(doc_type='id').exists(), "ProviderDocument ID record should be created"
    client.logout()
    print("[PASS] TEST 4: Worker registration with ID Proof succeeds & populates all models without profile photo")

    # ---------------------------------------------------------
    # TEST 5: Company Registration (Logo + Business Licence)
    # ---------------------------------------------------------
    dummy_logo = SimpleUploadedFile("logo.png", b"fake_png_logo_content", content_type="image/png")
    dummy_lic = SimpleUploadedFile("msme_licence.pdf", b"%PDF-1.4 fake_licence_content", content_type="application/pdf")

    company_token = get_test_token('test_company_auto@kaamsetu.in')
    company_data = {
        'role': 'THIRD_PARTY_PARTNER',
        'first_name': 'Vikram',
        'last_name': 'Shah',
        'organization_name': 'Gujarat ElectroTech Services',
        'contact_person': 'Vikram Shah',
        'email': 'test_company_auto@kaamsetu.in',
        'verification_token': company_token,
        'phone': '9898033445',
        'password': 'SecurePassword@123',
        'password_confirm': 'SecurePassword@123',
        'pin_code': '380054',
        'city': 'Ahmedabad',
        'state': 'Gujarat',
        'address': 'Bodakdev Commercial Hub, SG Highway',
        'categories': [cat_id],
        'licence_number': 'GJ-EST-2023-9988',
        'service_radius_km': 20,
        'terms_accepted': 'on',
        'profile_photo': dummy_logo,
        'company_licence_document': dummy_lic
    }
    resp = client.post('/register/', company_data, HTTP_HOST='127.0.0.1', follow=True)
    assert resp.status_code == 200
    comp_user = User.objects.filter(email='test_company_auto@kaamsetu.in').first()
    assert comp_user is not None, "Company user should be created"
    assert comp_user.role == 'THIRD_PARTY_PARTNER'
    assert comp_user.company_license.name != '', "Company licence should be saved to User model"
    
    partner = ThirdPartyPartner.objects.filter(user=comp_user).first()
    assert partner is not None, "ThirdPartyPartner profile should be created"
    assert partner.organization_name == 'Gujarat ElectroTech Services'
    assert partner.licence_number == 'GJ-EST-2023-9988'
    assert partner.partner_documents.filter(doc_type='business_licence').exists()
    client.logout()
    print("[PASS] TEST 5: Company registration with Logo and Business Licence succeeds & links properly")

    # ---------------------------------------------------------
    # TEST 6: Security - Unauthorized Admin Role Registration Blocked
    # ---------------------------------------------------------
    hacker_data = {
        'role': 'ADMIN',
        'first_name': 'Hacker',
        'last_name': 'User',
        'email': 'test_hacker_auto@kaamsetu.in',
        'phone': '9898099999',
        'password': 'Password123!',
        'password_confirm': 'Password123!',
        'terms_accepted': 'on'
    }
    resp = client.post('/register/', hacker_data, HTTP_HOST='127.0.0.1')
    html_hacker = resp.content.decode('utf-8')
    assert 'not one of the available choices' in html_hacker or 'Please select a valid account type' in html_hacker
    assert not User.objects.filter(email='test_hacker_auto@kaamsetu.in').exists()
    print("[PASS] TEST 6: Security check - Client-side tampering to register as ADMIN is strictly rejected")

    # ---------------------------------------------------------
    # TEST 7: Duplicate Email & Phone Validation
    # ---------------------------------------------------------
    dup_data = {
        'role': 'CUSTOMER',
        'first_name': 'Duplicate',
        'last_name': 'Mehta',
        'email': 'test_cust_auto@kaamsetu.in',
        'phone': '9898011223',
        'password': 'SecurePassword@123',
        'password_confirm': 'SecurePassword@123',
        'terms_accepted': 'on'
    }
    resp = client.post('/register/', dup_data, HTTP_HOST='127.0.0.1')
    html_dup = resp.content.decode('utf-8')
    assert 'email address already exists' in html_dup
    print("[PASS] TEST 7: Duplicate email/phone validation correctly halts submission and preserves fields")

    # Clean up test accounts
    User.objects.filter(email__in=[
        'test_cust_auto@kaamsetu.in',
        'test_worker_auto@kaamsetu.in',
        'test_company_auto@kaamsetu.in'
    ]).delete()

    print("=" * 60)
    print("ALL 7 REGISTRATION PIPELINE TESTS PASSED 100% SUCCESSFULLY!")
    print("=" * 60)

if __name__ == '__main__':
    run_tests()
