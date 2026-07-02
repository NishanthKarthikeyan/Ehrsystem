"""
Fix active nav highlighting across all standalone templates.
Replaces hardcoded active classes with dynamic Jinja2 active_view checks.
"""
import glob
import re

# Map of template filename -> their active_view value (from app.py)
template_active_map = {
    'home.html':               'home',
    'about.html':              'about',
    'services.html':           'services',
    'schemes.html':            'schemes',
    'support.html':            'support',
    'emergency.html':          'emergency',
    'patient_login.html':      'patient_login',
    'patient_register.html':   'patient_register',
    'doctor_login.html':       'doctor_login',
    'patient_dashboard.html':  'patient_dashboard',
    'doctor_dashboard.html':   'doctor_dashboard',
    'doctor_view_patient.html':'doctor_view_patient',
    'patient_recordview.html': 'patient_records',
    'patient_appointmentbook.html': 'patient_appointment',
    'patient_manage_profile.html':  'patient_profile',
}

# The standard nav block we want to produce (Jinja2 template)
# These are the nav links + the dynamic active class
NAV_LINKS = [
    ("home",      "Home",      "url_for('home')"),
    ("about",     "About",     "url_for('about')"),
    ("services",  "Services",  "url_for('services')"),
    ("schemes",   "Schemes",   "url_for('schemes_page')"),
    ("support",   "Support",   "url_for('support_page')"),
]
EMERGENCY_LINK = "url_for('emergency_page')"


def build_nav_block(indent='                    '):
    """Build the nav links with dynamic Jinja2 active class."""
    lines = []
    for key, label, route in NAV_LINKS:
        lines.append(
            f'{indent}<a href="{{{{ {route} }}}}" '
            f'{{%- if active_view == \'{key}\' %}} class="active"{{% endif -%}}>'
            f'{label}</a>'
        )
    # Emergency link
    lines.append(
        f'{indent}<a href="{{{{ {EMERGENCY_LINK} }}}}" '
        f'{{%- if active_view == \'emergency\' %}} class="active"{{% endif -%}} '
        f'id="emergency-nav-link">'
        f'<i class="fas fa-phone-alt"></i> Emergency</a>'
    )
    return '\n'.join(lines)


nav_block = build_nav_block()

# Regex to find existing nav block content between <nav class="header-nav"> and </nav>
NAV_PATTERN = re.compile(
    r'(<nav class="header-nav">).*?(</nav>)',
    re.DOTALL
)

for filepath in glob.glob('templates/*.html'):
    fname = filepath.split('\\')[-1]
    if fname == 'global_features.html':
        continue

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Only process files that have a header-nav
    if 'header-nav' not in content:
        continue

    def replace_nav(m):
        return m.group(1) + '\n' + nav_block + '\n                </nav>'

    new_content = NAV_PATTERN.sub(replace_nav, content, count=1)

    if new_content != content:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(new_content)
        print(f'Fixed: {fname}')
    else:
        print(f'Skipped (no change): {fname}')

print('Done.')
