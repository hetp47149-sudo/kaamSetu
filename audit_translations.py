import json

with open('backend/web/translations.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

en = data.get('en', {})
gu = data.get('gu', {})
hi = data.get('hi', {})

bad_keys = []
for k in en.keys():
    gu_val = gu.get(k, '')
    hi_val = hi.get(k, '')
    if '?' in gu_val or '?' in hi_val or not gu_val or not hi_val:
        bad_keys.append({
            'key': k,
            'en': en.get(k, ''),
            'gu': gu_val,
            'hi': hi_val
        })

with open('scripts/bad_translations.json', 'w', encoding='utf-8') as out:
    json.dump(bad_keys, out, indent=2, ensure_ascii=False)

print(f"Dumped {len(bad_keys)} problem translation keys to scripts/bad_translations.json")
