import sys
import os
import re
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')


template_dirs = [
    r'd:\KaamSetu\KaamSetu\backend\templates',
    r'd:\KaamSetu\KaamSetu\admin_panel\templates'
]

hash_regex = re.compile(r'<a\s+[^>]*href=[\'"]#[\'"][^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL)

found = []
for root_dir in template_dirs:
    for root, dirs, files in os.walk(root_dir):
        for f in files:
            if f.endswith('.html'):
                fpath = os.path.join(root, f)
                with open(fpath, 'r', encoding='utf-8', errors='ignore') as fp:
                    content = fp.read()
                    matches = hash_regex.findall(content)
                    for text in matches:
                        # clean up text
                        clean_text = ' '.join(text.strip().split())
                        if clean_text:
                            found.append((os.path.relpath(fpath, r'd:\KaamSetu\KaamSetu'), clean_text[:60]))

print(f"Total href='#' links with text: {len(found)}")
for path, text in found[:30]:
    print(f"  {path}: {text}")
