"""
Replace header blocks in all standalone templates with
{% include '_header.html' %} partial.
"""
import glob, re

# The shared include line we want to inject
INCLUDE_LINE = "    {% include '_header.html' %}\n"

# Pattern: matches from header open tag to its closing </header>
HEADER_PATTERN = re.compile(
    r'(\s*)(<!--[^>]*ticker[^>]*-->[\s\S]*?)?<header[\s\S]*?</header>',
    re.DOTALL
)

fixed = 0
for filepath in sorted(glob.glob('templates/*.html')):
    fname = filepath.split('\\')[-1]
    if fname in ('global_features.html', '_header.html'):
        continue

    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()

    # Only process files that have a full header block
    if '<header' not in content or 'header-container' not in content:
        continue

    # Find and replace the header block
    new_content = HEADER_PATTERN.sub(lambda m: '\n' + INCLUDE_LINE, content, count=1)

    if new_content != content:
        with open(filepath, 'w', encoding='utf-8') as f:
            f.write(new_content)
        fixed += 1
        print(f'Fixed: {fname}')
    else:
        print(f'Skipped: {fname}')

print(f'\nDone. Fixed {fixed} files.')
