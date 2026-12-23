import os
import sys
import django

# Setup Django environment with backend at index 0 of sys.path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'backend'))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
django.setup()

from django.test import Client
from accounts.models import User
from providers.models import ServiceProvider

def test_provider_dashboard():
    provider_user = User.objects.filter(role='INDIVIDUAL_PROVIDER').first()
    if not provider_user:
        provider_user = User.objects.create_user(
            username='test_provider_dbg',
            email='test_provider_dbg@kaamsetu.demo',
            password='Demo@123',
            role='INDIVIDUAL_PROVIDER'
        )
    provider, _ = ServiceProvider.objects.get_or_create(user=provider_user, defaults={'verification_status': 'verified'})

    client = Client(HTTP_HOST='127.0.0.1')
    client.force_login(provider_user)

    for tab in ['overview', 'requests', 'history', 'kyc']:
        url = f'/provider/dashboard/?tab={tab}'
        resp = client.get(url)
        print(f"Tab '{tab}': Status {resp.status_code}")
        if resp.status_code != 200:
            print(f"Error on tab {tab}: {resp.content[:500]}")
        assert resp.status_code == 200, f"Tab {tab} returned status {resp.status_code}"

    print("All provider dashboard tabs rendered successfully!")

if __name__ == '__main__':
    test_provider_dashboard()
