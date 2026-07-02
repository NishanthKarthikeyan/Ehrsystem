import glob
import re

LINK_TAG = '<link rel="stylesheet" href="{{ url_for(\'static\', filename=\'css/style.css\') }}" />'

link_replacements = {
    'href="home.html"': 'href="{{ url_for(\'home\') }}"',
    'href="about.html"': 'href="{{ url_for(\'about\') }}"',
    'href="services.html"': 'href="{{ url_for(\'services\') }}"',
    'href="schemes.html"': 'href="{{ url_for(\'schemes\') }}"',
    'href="support.html"': 'href="{{ url_for(\'support_page\') }}"',
    'href="emergency.html"': 'href="{{ url_for(\'emergency\') }}"',
    'href="patient_login.html"': 'href="{{ url_for(\'patient_login\') }}"',
    'href="doctor_login.html"': 'href="{{ url_for(\'doctor_login\') }}"',
    'href="patient_register.html"': 'href="{{ url_for(\'patient_register\') }}"',
    'href="doctor_dashboard.html"': 'href="{{ url_for(\'doctor_dashboard\') }}"',
    'href="patient_dashboard.html"': 'href="{{ url_for(\'patient_dashboard\') }}"',
}

for filepath in glob.glob('templates/*.html'):
    if 'global_features.html' in filepath:
        continue
        
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
        
    # Replace the main <style> block
    new_content = re.sub(r'<style>.*?</style>', LINK_TAG, content, flags=re.DOTALL)
    
    # Fix links
    for old, new in link_replacements.items():
        new_content = new_content.replace(old, new)
        
    # Add global_features if not present
    if '{% include \'global_features.html\' %}' not in new_content and '</body>' in new_content:
        new_content = new_content.replace('</body>', "    {% include 'global_features.html' %}\n</body>")
        
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)
        
print("Refactoring complete.")
