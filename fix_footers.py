import os
import glob
import re

template_dir = r'd:\ehr management\templates'
html_files = glob.glob(os.path.join(template_dir, '*.html'))

def replace_footer_links(content):
    pattern = re.compile(r'<h4>Resources</h4>\s*<ul>\s*<li>.*?</li>\s*<li>.*?</li>\s*<li>.*?</li>\s*<li>.*?</li>\s*</ul>', re.DOTALL)
    
    replacement = '''<h4>Resources</h4>
                <ul>
                    <li><a href="{{ url_for('support_page') }}#faq">FAQs</a></li>
                    <li><a href="{{ url_for('support_page') }}">Help Center</a></li>
                    <li><a href="{{ url_for('privacy_page') }}">Privacy Policy</a></li>
                    <li><a href="{{ url_for('terms_page') }}">Terms of Service</a></li>
                </ul>'''
    
    return pattern.sub(replacement, content)

for f in html_files:
    with open(f, 'r', encoding='utf-8') as file:
        content = file.read()
    
    new_content = replace_footer_links(content)
    
    if new_content != content:
        with open(f, 'w', encoding='utf-8') as file:
            file.write(new_content)
        print(f'Updated {os.path.basename(f)}')
