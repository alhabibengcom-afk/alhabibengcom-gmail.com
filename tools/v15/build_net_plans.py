# Internal net-area floor plans (MEP loads). Each unit polygon is repainted in its own colour and
# labelled with its code and NET area. Usage: build_net_plans.py <brands dir> <units_net.json> <out dir>
import json, re, sys, statistics
from collections import Counter
from PIL import Image, ImageDraw, ImageFont
B, UJ, OUT = sys.argv[1:4]
U = {u['id']: u for u in json.load(open(UJ, encoding='utf-8'))}
t = open(B + '/unit-data.js', encoding='utf-8').read()
D, _ = json.JSONDecoder().raw_decode(t[re.search(r'UNIT_DRAWINGS\s*=\s*', t).end():])
FB = '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'; FR = '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
PATCH = {'f1': [(100, 986, 137, 1017), (188, 986, 230, 1017, (244, 245, 244)), (1606, 200, 1636, 222), (750, 1420, 780, 1440)]}
def lum(c): return 0.299*c[0]+0.587*c[1]+0.114*c[2]
for f in ['b1', 'g', 'f1', 'f2']:
    im = Image.open(f'{B}/assets/plan-v15-{f}.webp').convert('RGB')
    W, H = im.size; kx, ky = W/1108, H/1100
    px = im.load(); d = ImageDraw.Draw(im); labels = []
    # leftovers of the drawing's gross labels that fall outside the unit outlines
    for r in PATCH.get(f, []):
        ring = [px[x, y] for x in range(r[0]-4, r[2]+4) for y in (r[1]-4, r[3]+3)] + [px[x, y] for y in range(r[1], r[3]) for x in (r[0]-4, r[2]+3)]
        d.rectangle(r[:4], fill=r[4] if len(r) > 4 else Counter(ring).most_common(1)[0][0])
    for k, dr in D.items():
        u = U[k]
        if u['f'] != f: continue
        pts = [(x*kx, y*ky) for x, y in dr['polygon']]
        m = Image.new('L', im.size, 0); ImageDraw.Draw(m).polygon(pts, fill=255)
        bb = m.getbbox(); mp = m.load(); cs = []
        for yy in range(bb[1], bb[3], 3):
            for xx in range(bb[0], bb[2], 3):
                if mp[xx, yy]: cs.append(px[xx, yy])
        col = tuple(int(statistics.median(c[i] for c in cs)) for i in range(3)) if cs else (230, 230, 230)
        d.polygon(pts, fill=col, outline=(40, 40, 40), width=2)
        labels.append((k, m, bb, col))
    for k, m, bb, col in labels:
        u = U[k]; mp = m.load()
        # label at the polygon's visual centre (mask centroid)
        xs = ys = n = 0
        for yy in range(bb[1], bb[3], 2):
            for xx in range(bb[0], bb[2], 2):
                if mp[xx, yy]: xs += xx; ys += yy; n += 1
        cx, cy = xs/n, ys/n
        def run(x0, y0, dx, dy):
            n = 0
            while 0 <= x0+n*dx < W and 0 <= y0+n*dy < H and mp[int(x0+n*dx), int(y0+n*dy)]: n += 1
            return n
        # widest free horizontal span near the centre (try a few rows), then height at that column
        best = (0, cx, cy)
        for oy in range(-int((bb[3]-bb[1])*.25), int((bb[3]-bb[1])*.25)+1, 4):
            y0 = int(cy+oy)
            if not (0 <= y0 < H) or not mp[int(cx), y0]: continue
            l, r = run(cx, y0, -1, 0), run(cx, y0, 1, 0)
            span = min(run(cx-l+ (l+r)/2, y0+i, 1, 0) + run(cx-l+(l+r)/2, y0+i, -1, 0) for i in (-12, 0, 12))
            if span > best[0]: best = (span, cx - l + (l+r)/2, y0)
        bw, cx, cy = best
        bh = run(cx, cy, 0, 1) + run(cx, cy, 0, -1)
        cy = cy - run(cx, cy, 0, -1) + bh/2
        tc = (255, 255, 255) if lum(col) < 150 else (20, 20, 20)
        sc = (30, 30, 30) if tc[0] > 128 else (255, 255, 255)
        l1, l2 = k, f"{u['net']:,.2f} m²"
        size = 30
        while size > 9:
            f1, f2 = ImageFont.truetype(FB, size), ImageFont.truetype(FR, int(size*.9))
            w = max(d.textlength(l1, font=f1), d.textlength(l2, font=f2))
            if w <= bw*0.92 and size*2.2 <= bh*0.95: break
            size -= 1
        if bw < bh*0.6 and size < 14:  # tall narrow unit: still write horizontally but allow small
            pass
        d.text((cx, cy - size*0.55), l1, font=f1, fill=tc, anchor='mm', stroke_width=max(2, size//9), stroke_fill=sc)
        d.text((cx, cy + size*0.6), l2, font=f2, fill=tc, anchor='mm', stroke_width=max(2, size//9), stroke_fill=sc)
    im.save(f'{OUT}/net-{f}.jpg', quality=90)
    print(f, 'ok')
