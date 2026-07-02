"""
Fix logo URL (broken Wikipedia) and header-title wrapping across all templates.
"""
import glob
import re

OLD_LOGO = 'https://upload.wikimedia.org/wikipedia/commons/8/81/TamilNadu_Logo.svg'
NEW_LOGO = "{{ url_for('static', filename='img/tn_logo.svg') }}"

# Old logo-container block
OLD_LOGO_BLOCK = f'''<div class="logo-container">
                <img src="{OLD_LOGO}" alt="Tamil Nadu Government Logo" />
                <div class="header-title">EHR Management System</div>
            </div>'''

NEW_LOGO_BLOCK = f'''<a href="{{{{ url_for('home') }}}}" class="logo-container" title="EHR Management System - Home">
                <img src="{NEW_LOGO}" 
                     alt="Tamil Nadu Government Logo"
                     onerror="this.style.display='none'; this.nextElementSibling.style.display='flex';" />
                <div class="logo-fallback-icon" style="display:none; width:42px; height:42px; background:linear-gradient(135deg,#2563eb,#1e3a5f); border-radius:10px; align-items:center; justify-content:center;">
                    <i class="fas fa-hospital" style="color:white; font-size:1.3rem;"></i>
                </div>
                <div class="logo-text">
                    <span class="header-title">EHR Management</span>
                    <span class="header-subtitle">Govt. of Tamil Nadu</span>
                </div>
            </a>'''

fixed = 0
for filepath in sorted(glob.glob('templates/*.html')):
    fname = filepath.split('\\')[-1]
    if fname == 'global_features.html':
        continue
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    if OLD_LOGO not in content:
        continue
    
    new_content = content.replace(OLD_LOGO_BLOCK, NEW_LOGO_BLOCK)
    
    # fallback: if exact block didn't match, just replace the img src
    if OLD_LOGO in new_content:
        new_content = new_content.replace(OLD_LOGO, NEW_LOGO)
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)
    fixed += 1
    print(f'Fixed: {fname}')

print(f'\nTotal fixed: {fixed}')
