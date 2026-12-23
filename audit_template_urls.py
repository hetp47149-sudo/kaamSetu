import os
import sys
import re
import django

sys.path.insert(0, r'd:\KaamSetu\KaamSetu\backend')
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'kaamsetu.settings')
django.setup()

from django.urls import get_resolver

resolver = get_resolver()
url_patterns = set()

def list_urls(patterns, prefix=''):
    for p in patterns:
        if hasattr(p, 'url_patterns'):
            list_urls(p.url_patterns, prefix + str(p.pattern))
        else:
            if hasattr(p, 'name') and p.name:
                url_patterns.add(p.name)

list_urls(resolver.url_patterns)
print(f"Total registered named routes: {len(url_patterns)}")

template_dirs = [
    r'd:\KaamSetu\KaamSetu\backend\templates',
    r'd:\KaamSetu\KaamSetu\admin_panel\templates'
]

url_tag_regex = re.compile(r'\{%\s*url\s+[\'"]([^\'"\s]+)[\'"]')
broken_urls = []
checked = 0

for root_dir in template_dirs:
    for root, dirs, files in os.walk(root_dir):
        for f in files:
            if f.endswith('.html'):
                fpath = os.path.join(root, f)
                with open(fpath, 'r', encoding='utf-8', errors='ignore') as fp:
                    content = fp.read()
                    matches = url_tag_regex.findall(content)
                    for m in matches:
                        checked += 1
                        if m not in url_patterns:
                            broken_urls.append((fpath, m))

print(f"Total url tags checked in templates: {checked}")
if broken_urls:
    print(f"Found {len(broken_urls)} broken url tags:")
    for f, u in set(broken_urls):
        print(f"  {os.path.basename(f)} -> {u}")
else:
    print("ALL TEMPLATE {% url %} TAGS MATCH REGISTERED DJANGO ROUTES!")
