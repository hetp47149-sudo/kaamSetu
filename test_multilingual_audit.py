import os
import sys
from pathlib import Path

BASE_DIR = Path('backend').resolve()
sys.path.insert(0, str(BASE_DIR))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')

import django
django.setup()

from django.test import Client
from web.i18n import TRANSLATIONS, SUPPORTED_LANGUAGES, TranslationDict
from accounts.models import User

def run_multilingual_audit():
    print("=======================================================")
    print("          KAAMSETU MULTILINGUAL AUDIT SUITE           ")
    print("=======================================================")

    failures = []

    # 1. Supported Languages
    print(f"\n1. SUPPORTED LANGUAGES: {SUPPORTED_LANGUAGES}")
    if set(SUPPORTED_LANGUAGES) != {'en', 'gu', 'hi'}:
        failures.append("Supported languages mismatch")

    for lang in SUPPORTED_LANGUAGES:
        keys_count = len(TRANSLATIONS.get(lang, {}))
        print(f"   - Language '{lang}': {keys_count} translation keys")

    # 2. Key Consistency
    en_keys = set(TRANSLATIONS.get('en', {}).keys())
    gu_keys = set(TRANSLATIONS.get('gu', {}).keys())
    hi_keys = set(TRANSLATIONS.get('hi', {}).keys())

    missing_gu = en_keys - gu_keys
    missing_hi = en_keys - hi_keys

    print(f"\n2. KEY CONSISTENCY AUDIT:")
    print(f"   - Keys in EN: {len(en_keys)}")
    print(f"   - Keys in GU: {len(gu_keys)} (Missing: {len(missing_gu)})")
    print(f"   - Keys in HI: {len(hi_keys)} (Missing: {len(missing_hi)})")

    if missing_gu:
        failures.append(f"{len(missing_gu)} keys missing in GU")
    if missing_hi:
        failures.append(f"{len(missing_hi)} keys missing in HI")

    # 3. Corrupted Characters Audit (Check for '???' corruption)
    corrupted_gu = [k for k, v in TRANSLATIONS.get('gu', {}).items() if '??' in v]
    corrupted_hi = [k for k, v in TRANSLATIONS.get('hi', {}).items() if '??' in v]

    print(f"\n3. CORRUPTED CHARACTERS AUDIT:")
    print(f"   - Question-mark corruption in GU: {len(corrupted_gu)}")
    print(f"   - Question-mark corruption in HI: {len(corrupted_hi)}")

    if corrupted_gu:
        failures.append(f"Corrupted keys in GU: {corrupted_gu[:5]}")
    if corrupted_hi:
        failures.append(f"Corrupted keys in HI: {corrupted_hi[:5]}")

    # 4. Language Switcher & Cookie Persistence
    print(f"\n4. LANGUAGE SWITCHER HTTP TESTS:")
    client = Client()

    test_matrix = [
        ('gu', 'ગુજરાતી', 'કામસેતુ'),
        ('hi', 'हिंदी', 'कामसेतु'),
        ('en', 'English', 'KaamSetu'),
    ]

    for lang_code, label, brand in test_matrix:
        # Switch language with referer containing a stale query param
        switch_url = f'/switch-language/?lang={lang_code}'
        resp = client.get(switch_url, HTTP_REFERER='/customer/?lang=fr&tab=active')
        
        # Verify redirect sanitization (should strip ?lang=fr)
        if resp.status_code != 302:
            failures.append(f"Switch to {lang_code} returned status {resp.status_code}")
        
        target = resp.url
        if 'lang=' in target:
            failures.append(f"Redirect target still contains lang parameter: {target}")

        cookie_val = resp.cookies.get('kaamsetu_lang').value if 'kaamsetu_lang' in resp.cookies else None
        if cookie_val != lang_code:
            failures.append(f"Cookie kaamsetu_lang expected {lang_code}, got {cookie_val}")

        # Check landing page HTML
        resp_landing = client.get('/')
        html = resp_landing.content.decode('utf-8')
        has_lang_attr = f'lang="{lang_code}"' in html
        print(f"   - Switched to '{lang_code}': status={resp.status_code}, redirect='{target}', cookie='{cookie_val}', html_lang_ok={has_lang_attr}")

        if not has_lang_attr:
            failures.append(f"Landing page missing lang=\"{lang_code}\" attribute")

    # 5. Auth Pages Multilingual UI (login & register)
    print(f"\n5. AUTH PAGES MULTILINGUAL RENDERING:")
    client.get('/switch-language/?lang=gu', HTTP_REFERER='/')
    
    login_html = client.get('/login/').content.decode('utf-8')
    has_login_lang = 'lang="gu"' in login_html
    has_login_selector = 'switch-language' in login_html
    print(f"   - /login/ in Gujarati: html_lang_ok={has_login_lang}, selector_present={has_login_selector}")
    if not has_login_lang or not has_login_selector:
        failures.append("Login page failed Gujarati rendering or missing language selector")

    register_html = client.get('/register/').content.decode('utf-8')
    has_reg_lang = 'lang="gu"' in register_html
    has_reg_selector = 'switch-language' in register_html
    print(f"   - /register/ in Gujarati: html_lang_ok={has_reg_lang}, selector_present={has_reg_selector}")
    if not has_reg_lang or not has_reg_selector:
        failures.append("Register page failed Gujarati rendering or missing language selector")

    # Reset back to English
    client.get('/switch-language/?lang=en', HTTP_REFERER='/')

    # 6. Database Synchronization for Authenticated Users
    print(f"\n6. USER MODEL DATABASE SYNCHRONIZATION:")
    customer = User.objects.filter(role='CUSTOMER').first()
    if customer:
        client.force_login(customer)
        client.get('/switch-language/?lang=hi', HTTP_REFERER='/customer/')
        customer.refresh_from_db()
        print(f"   - Authenticated User {customer.username}: User.language in MariaDB = '{customer.language}'")
        if customer.language != 'hi':
            failures.append(f"User language in DB expected 'hi', got '{customer.language}'")
        
        # Switch back to en
        client.get('/switch-language/?lang=en', HTTP_REFERER='/customer/')
        customer.refresh_from_db()
        print(f"   - Reverted to 'en': User.language in MariaDB = '{customer.language}'")
        client.logout()

    print("\n=======================================================")
    if failures:
        print(f"AUDIT FAILED with {len(failures)} issue(s):")
        for f in failures:
            print(f"  [FAIL] {f}")
        sys.exit(1)
    else:
        print("[SUCCESS] ALL MULTILINGUAL AUDIT CHECKS PASSED PERFECTLY (100% CLEAN)")
        print("=======================================================")

if __name__ == '__main__':
    run_multilingual_audit()
