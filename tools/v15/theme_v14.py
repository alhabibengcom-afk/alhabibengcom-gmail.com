# Re-theme the guide to the v14 leasing-guide look (Dec 2026): cool off-white #f4f6fd, white cards, slate ink #2b3236,
# dark bands #1b2326, teal accent #1d9c9f/#16868a, gold #ffbe10 for available-unit frames, Alexandria font.
# Use colours (restaurants, fashion, ...) are left alone: they already match the v14 use key.
import colorsys, re, sys
EXPLICIT = {'#e2c38b': '#5fb7bb', '#c8902c': '#ffbe10', '#94472c': '#16868a', '#204c4b': '#16868a', '#304b3e': '#16868a',
            '#d5b47d': '#5fb7bb', '#dabb87': '#5fb7bb', '#a8834a': '#16868a', '#d59d3b': '#ffbe10', '#cb9a4e': '#ffbe10',
            '#f7f4ee': '#f4f6fd', '#945028': '#16868a', '#f7f5ee': '#f4f6fd', '#f4f1e9': '#f4f6fd'}
def hx(r, g, b): return '#%02x%02x%02x' % (r, g, b)
def classify(r, g, b):
    h, l, s = colorsys.rgb_to_hls(r / 255, g / 255, b / 255)
    lum = 0.2126 * (r / 255) ** 2.2 + 0.7152 * (g / 255) ** 2.2 + 0.0722 * (b / 255) ** 2.2
    if lum >= 0.95: return (255, 255, 255) if lum > 0.985 else (244, 246, 253)
    if lum >= 0.80 and s < 0.6: return (237, 242, 248) if lum > 0.88 else (223, 229, 236)
    if s < 0.45 and lum <= 0.06: return (27, 35, 38)
    if s < 0.45 and lum <= 0.22: return (43, 50, 54)
    if s < 0.25 and lum < 0.5: return (105, 117, 123)
    return None
def map_hex(m):
    v = m.group(0).lower()
    if v in EXPLICIT: return EXPLICIT[v]
    if len(v) == 4: v = '#' + ''.join(c * 2 for c in v[1:])
    if v in ('#ffffff', '#000000'): return m.group(0)
    r, g, b = int(v[1:3], 16), int(v[3:5], 16), int(v[5:7], 16)
    c = classify(r, g, b)
    return hx(*c) if c else m.group(0)
def map_rgba(m):
    r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
    if (r, g, b) == (226, 195, 139): c = (29, 156, 159)
    else: c = classify(r, g, b)
    return m.group(0) if not c else f'rgba({c[0]},{c[1]},{c[2]},{m.group(4)})'
FONT = "Alexandria,Arabic,system-ui,sans-serif"
def map_font(m):
    v = m.group(1)
    if 'monospace' in v or 'Alexandria' in v: return m.group(0)
    return 'font-family:' + FONT
def theme(css):
    css = re.sub(r'#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b(?![0-9a-fA-F])', map_hex, css)
    css = re.sub(r'rgba\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*,\s*([\d.]+)\s*\)', map_rgba, css)
    css = re.sub(r'font-family:\s*([^;}]*)', map_font, css)
    css = re.sub(r'(\bfont:[^;}]*?\d(?:px|rem|em|%)(?:/[\d.]+(?:px|rem|em)?)?\s+)(?!Alexandria)(?=[A-Za-z"])', r'\1Alexandria,', css)
    # any remaining shorthand: put Alexandria first and drop the decorative serif
    def short(m):
        v = m.group(1)
        if 'Alexandria' in v or 'inherit' in v: return m.group(0)
        ends = [x.end() for x in re.finditer(r'(?:\)|\d(?:px|rem|em|%|vw|vh)?)(?:/[\d.]+(?:px|rem|em)?)?\s+(?=[A-Za-z"])', v)]
        if not ends: return m.group(0)
        e = ends[-1]
        fam = re.sub(r'(?<![-\w])(Edition|Georgia|serif)\b,?\s*', '', v[e:]).strip(', ') or 'sans-serif'
        return 'font:' + v[:e] + 'Alexandria,' + fam
    css = re.sub(r'\bfont:\s*([^;}]*)', short, css)
    return css
if __name__ == '__main__':
    fontcss = open(sys.argv[1], encoding='utf-8').read()
    for p in sys.argv[2:]:
        s = open(p, encoding='utf-8').read(); n = theme(s)
        if p.endswith('styles.css') and 'family:Alexandria;' not in n: n = fontcss + n
        open(p, 'w', encoding='utf-8').write(n); print('themed', p)
