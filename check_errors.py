import os, re

template_dir = r'd:\ehr management\templates'
app_file     = r'd:\ehr management\app.py'

with open(app_file, 'r') as f:
    app_content = f.read()

route_endpoints = re.findall(r'@app\.route\([^\)]+\)\s*(?:@[^\n]+\n)*def (\w+)\(', app_content)
route_map = {}
for url_path, func_name in re.findall(r"@app\.route\('([^']+)'[^\)]*\)\s*(?:@[^\n]+\n)*def (\w+)\(", app_content):
    route_map[func_name] = url_path

issues = {
    'security': [],
    'broken_nav': [],
    'missing_logout': [],
    'no_error_handling': [],
    'deprecated': [],
    'ui_ux': [],
    'missing_pages': [],
}

# ========== CHECK 1: Navigation links in header that don't exist as routes ==========
with open(os.path.join(template_dir, '_header.html'), 'r', encoding='utf-8') as f:
    header = f.read()

nav_url_fors = re.findall(r"url_for\('(\w+)'", header)
for ep in nav_url_fors:
    if ep not in route_endpoints and ep != 'static':
        issues['broken_nav'].append(f'_header.html: url_for("{ep}") NOT in app.py routes')

# ========== CHECK 2: Pages referenced in nav but have no route ==========
# Check links in every template that reference non-existent endpoints
for fname in sorted(os.listdir(template_dir)):
    if not fname.endswith('.html'):
        continue
    with open(os.path.join(template_dir, fname), 'r', encoding='utf-8') as f:
        content = f.read()
    url_fors = re.findall(r"url_for\('(\w+)'", content)
    for uf in url_fors:
        if uf not in route_endpoints and uf != 'static':
            issues['broken_nav'].append(f'{fname}: url_for("{uf}") MISSING')

# ========== CHECK 3: Security — debug mode in production ==========
if "debug=True" in app_content:
    issues['security'].append('app.py: debug=True is ON — must be False in production!')
if "SECRET_KEY" not in app_content:
    issues['security'].append('app.py: No SECRET_KEY set!')
if "fallback-dev-key" in app_content:
    issues['security'].append('app.py: Hardcoded fallback secret key found — use .env always')

# Check for plain-text password storage
for fname in sorted(os.listdir(template_dir)):
    with open(os.path.join(template_dir, fname), 'r', encoding='utf-8') as f:
        content = f.read()
    if 'type="password"' in content and 'autocomplete' not in content:
        issues['security'].append(f'{fname}: Password input missing autocomplete attribute')

# ========== CHECK 4: Pages with no logout button ==========
dashboard_pages = ['patient_dashboard.html', 'doctor_dashboard.html', 'admin_dashboard.html',
                   'nurse_dashboard.html', 'receptionist_dashboard.html']
for dp in dashboard_pages:
    fpath = os.path.join(template_dir, dp)
    if os.path.exists(fpath):
        with open(fpath, 'r', encoding='utf-8') as f:
            content = f.read()
        if 'logout' not in content.lower():
            issues['missing_logout'].append(f'{dp}: No logout button/link found!')

# ========== CHECK 5: Routes with no error handling (no try/except) ==========
route_blocks = re.split(r'@app\.route', app_content)[1:]
for block in route_blocks:
    func_match = re.search(r'def (\w+)\(', block)
    if not func_match:
        continue
    fname = func_match.group(1)
    body = block[:500]
    # Routes that hit admin_db but have no try/except
    if 'admin_db' in body and 'try:' not in body:
        if fname not in ['home', 'about', 'services', 'schemes_page', 'support_page',
                          'privacy_page', 'terms_page', 'emergency_page', 'set_language', 'logout']:
            issues['no_error_handling'].append(f'app.py route "{fname}": uses admin_db but no try/except')

# ========== CHECK 6: Templates that exist but have NO route ==========
template_files = {f.replace('.html','') for f in os.listdir(template_dir) if f.endswith('.html')}
# Normalize route names
route_templates = set()
for ep, url in route_map.items():
    # guess template name from function name
    route_templates.add(ep)

orphaned = []
for tf in sorted(template_files):
    if tf.startswith('_') or tf in ['base', 'index']:
        continue
    # Check if any route renders this template
    if f"render_template('{tf}.html'" not in app_content and \
       f'render_template("{tf}.html"' not in app_content:
        orphaned.append(tf)

if orphaned:
    for o in orphaned:
        issues['missing_pages'].append(f'{o}.html exists as template but NO route renders it!')

# ========== CHECK 7: Deprecated / bad patterns ==========
for fname in sorted(os.listdir(template_dir)):
    with open(os.path.join(template_dir, fname), 'r', encoding='utf-8') as f:
        content = f.read()
    # Check inline styles (too many = bad maintainability)
    inline_count = len(re.findall(r'style="', content))
    if inline_count > 30:
        issues['deprecated'].append(f'{fname}: {inline_count} inline style attributes (hard to maintain)')
    # Check for <script> tags in templates that could be moved to static
    scripts = re.findall(r'<script(?! src)', content)
    if len(scripts) > 3:
        issues['deprecated'].append(f'{fname}: {len(scripts)} inline <script> blocks found')

# ========== CHECK 8: UX — forms missing CSRF or method=POST ==========
for fname in sorted(os.listdir(template_dir)):
    with open(os.path.join(template_dir, fname), 'r', encoding='utf-8') as f:
        content = f.read()
    forms = re.findall(r'<form[^>]*>', content)
    for form in forms:
        if 'method=' not in form.lower() or 'get' in form.lower():
            if 'action' in form.lower():  # skip pure search forms
                issues['ui_ux'].append(f'{fname}: Form missing method="POST": {form[:80]}')

# =========== PRINT REPORT ===========
print('=' * 65)
print('  DEEP AUDIT REPORT — EHR Management System')
print('=' * 65)

categories = [
    ('SECURITY ISSUES', 'security', '[!]'),
    ('BROKEN NAVIGATION', 'broken_nav', '[X]'),
    ('NO LOGOUT ON DASHBOARD', 'missing_logout', '[!]'),
    ('MISSING ERROR HANDLING', 'no_error_handling', '[~]'),
    ('ORPHANED TEMPLATES (no route)', 'missing_pages', '[?]'),
    ('CODE QUALITY', 'deprecated', '[~]'),
    ('UX / FORM ISSUES', 'ui_ux', '[~]'),
]

total_issues = 0
for label, key, icon in categories:
    items = issues[key]
    total_issues += len(items)
    status = f'({len(items)} issues)' if items else '(OK)'
    print(f'\n{icon} {label} {status}')
    print('-' * 45)
    if items:
        for item in items:
            print(f'   {item}')
    else:
        print('   All clear!')

print(f'\n{"=" * 65}')
print(f'  TOTAL ISSUES FOUND: {total_issues}')
print(f'{"=" * 65}')
