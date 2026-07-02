import glob

for filepath in glob.glob('templates/*.html'):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
        
    new_content = content.replace("url_for('schemes')", "url_for('schemes_page')")
    new_content = new_content.replace("url_for('emergency')", "url_for('emergency_page')")
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(new_content)
