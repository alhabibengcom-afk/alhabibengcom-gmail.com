# HTML for the internal net-area plans PDF (A3 landscape, one floor per page).
# Usage: build_net_plans_pdf.py <brands dir> <units_net.json> <net plan dir>  -> <dir>/net-plans.html
import json, sys
B, UJ, OUT = sys.argv[1:4]
U = json.load(open(UJ, encoding='utf-8'))
FL = [('b1', 'البدروم', 'Basement'), ('g', 'الدور الأرضي', 'Ground floor'), ('f1', 'الدور الأول', 'First floor'), ('f2', 'الدور الثاني', 'Second floor')]
def n(v): return f'{v:,.2f}'
tot = sum(u['net'] for u in U)
pages = []
for f, ar, en in FL:
    us = [u for u in U if u['f'] == f]; s = sum(u['net'] for u in us)
    ter = sum(u['extra'] or 0 for u in us)
    tline = f'<div class="st"><b dir="ltr">{n(ter)} m²</b><span>تراسات خارجية (غير مسقوفة، غير محسوبة في الصافي)</span></div>' if ter else ''
    pages.append(f'''<section class="pg"><figure><img src="net-{f}.jpg" alt=""></figure><aside>
<p class="tag">نسخة داخلية للمكتب الفني · مساحات صافية</p>
<h2>{ar}<small>{en} · Net areas</small></h2>
<div class="st"><b>{len(us)}</b><span>وحدة</span></div>
<div class="st"><b dir="ltr">{n(s)} m²</b><span>إجمالي المساحة الصافية للدور</span></div>{tline}
<p class="nt">المكتوب على كل وحدة: كود الوحدة ثم المساحة الصافية داخل حدودها (Net m²) لحساب أحمال الكهرباء والتكييف.</p>
<p class="nt">الأرقام الرمادية الصغيرة خارج الوحدات (جراج، إدارة، ممرات، تراسات Outdoor) من الرسم الأصلي وليست مساحات وحدات.</p>
<p class="nt">الوحدات المضمومة (مثل G07-12) مساحتها مجموع صافي الوحدات الداخلة فيها.</p>
<p class="ft">هابينس بلازا · قنا الجديدة<br>إجمالي صافي الوحدات بالمول: <bdi dir="ltr">{n(tot)} m²</bdi> · {len(U)} وحدة<br>المصدر: بيانات الوحدات من الدرايف · نوفمبر 2026</p>
</aside></section>''')
css = f'''@font-face{{font-family:Arabic;src:url(file://{B}/assets/7314b041ae057b.woff) format('woff')}}
@font-face{{font-family:Arabic;src:url(file://{B}/assets/9cebf9be7d6eee.woff) format('woff');font-weight:700}}
@page{{size:420mm 297mm;margin:0}}*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:Arabic,sans-serif;color:#1f2a26}}
.pg{{width:420mm;height:297mm;display:grid;grid-template-columns:300mm 1fr;gap:8mm;padding:10mm;page-break-after:always;background:#fff}}
.pg:last-child{{page-break-after:auto}}
figure{{display:flex;align-items:center;justify-content:center;height:277mm}}figure img{{max-width:100%;max-height:100%}}
aside{{direction:rtl;border-inline-start:.4mm solid #ddd6c6;padding-inline-start:8mm;display:flex;flex-direction:column;gap:4mm}}
.tag{{align-self:flex-start;background:#b3261e;color:#fff;font-weight:700;font-size:11pt;padding:1.5mm 4mm;border-radius:1.5mm}}
h2{{font-size:26pt;color:#1f362d;line-height:1.2;margin-top:2mm}}h2 small{{display:block;font-size:12pt;color:#7b7f78;font-weight:400;margin-top:1mm}}
.st{{border:.3mm solid #e4dccb;border-radius:2mm;padding:3mm 4mm;background:#faf7f0}}.st b{{display:block;font-size:20pt;color:#1f362d;text-align:right}}.st span{{font-size:10.5pt;color:#555}}
.nt{{font-size:10pt;line-height:1.6;color:#444}}
.ft{{margin-top:auto;font-size:9pt;color:#8a8e88;line-height:1.6}}'''
open(OUT + '/net-plans.html', 'w', encoding='utf-8').write(f'<!doctype html><html lang="ar"><head><meta charset="utf-8"><title>Happiness Plaza Net Area Plans</title><style>{css}</style></head><body>{"".join(pages)}</body></html>')
print('ok', round(tot, 2))
