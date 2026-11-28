# Internal net-area workbook (MEP loads). Usage: build_net_xlsx.py <units_net.json> <drive_units.txt> <site-config.json> <lease61.json> <out.xlsx>
import json, sys
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
UJ, DU, CF, LJ, OUT = sys.argv[1:6]
U = json.load(open(UJ, encoding='utf-8'))
CH = {l.split('|')[0]: l.strip().split('|')[2] for l in open(DU, encoding='utf-8') if l.strip()}
P2 = set(json.load(open(CF, encoding='utf-8'))['phase2']); L61 = set(json.load(open(LJ, encoding='utf-8')))
FLN = {'b1': 'البدروم', 'g': 'الدور الأرضي', 'f1': 'الدور الأول', 'f2': 'الدور الثاني'}
CHN = {'H': 'إيجار - الحبيب', 'O': 'غير مطروحة - مباعة', 'S': 'تشغيل ذاتي', 'X': 'بيع ثم إيجار'}
MANDATED = {'F38', 'F39', 'F40', 'F41', 'F42', 'F42-1', 'F43', 'F44'}
def chan(k):
    if k in ('F36', 'F37'): return CHN['H']
    if k in MANDATED: return 'إيجار - المالك (مفوض)'
    return CHN[CH[k]]
def stg(u):
    if u['id'] in P2: return 'STG 1 T', 'يونيو 2027'
    if u['f'] == 'b1': return 'STG 3', 'ديسمبر 2027'
    return 'STG 2', 'ديسمبر 2027'
order = ['b1', 'g', 'f1', 'f2']
U.sort(key=lambda u: order.index(u['f']))
F = 'Arial'; thin = Side(style='thin', color='C9C2B2'); BD = Border(left=thin, right=thin, top=thin, bottom=thin)
HF = PatternFill('solid', start_color='1F362D'); TF = PatternFill('solid', start_color='EFE8D8'); RF = PatternFill('solid', start_color='B3261E')
wb = Workbook(); ws = wb.active; ws.title = 'Net Area'; ws.sheet_view.rightToLeft = True
ws['A1'] = 'هابينس بلازا · جدول المساحات الصافية للوحدات (Net Area)'; ws['A1'].font = Font(name=F, bold=True, size=14, color='1F362D')
ws['A2'] = 'نسخة داخلية للمكتب الفني لحساب أحمال الكهرباء والتكييف · لا تُرسل للبراندات'; ws['A2'].font = Font(name=F, bold=True, size=10, color='FFFFFF'); ws['A2'].fill = RF
ws.merge_cells('A2:F2')
ws['A3'] = 'المصدر: بيانات الوحدات من الدرايف (المساحة الصافية داخل حدود الوحدة، والمرحلة من عمود STG) · نوفمبر 2026'; ws['A3'].font = Font(name=F, size=9, color='666666')
H = ['الوحدة', 'الدور', 'النشاط', 'المرحلة (STG)', 'موعد التشغيل', 'قناة التسويق', 'الحالة', 'ضمن الـ61 المطروحة للإيجار', 'المساحة الصافية م²', 'تراس خارجي م²', 'الوحدات المضمومة']
R0 = 5
for i, h in enumerate(H, 1):
    c = ws.cell(R0, i, h); c.font = Font(name=F, bold=True, color='FFFFFF'); c.fill = HF; c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True); c.border = BD
for r, u in enumerate(U, R0 + 1):
    s, d = stg(u)
    row = [u['id'], FLN[u['f']], u['cat'], s, d, chan(u['id']), u['status'], 'نعم' if u['id'] in L61 else 'لا', u['net'], u['extra'], ' + '.join(u['parts']) if u['parts'] else None]
    for i, v in enumerate(row, 1):
        c = ws.cell(r, i, v); c.font = Font(name=F, size=10); c.border = BD
        if i in (9, 10): c.number_format = '#,##0.00;-#,##0.00;"-"'; c.font = Font(name=F, size=10, color='0000FF')
        if i in (1, 2, 4, 5, 8): c.alignment = Alignment(horizontal='center')
last = R0 + len(U); tr = last + 1
ws.cell(tr, 1, 'الإجمالي'); ws.cell(tr, 8, f'=COUNTIF(H{R0+1}:H{last},"نعم")')
ws.cell(tr, 9, f'=SUM(I{R0+1}:I{last})'); ws.cell(tr, 10, f'=SUM(J{R0+1}:J{last})')
for i in range(1, 12):
    c = ws.cell(tr, i); c.font = Font(name=F, bold=True); c.fill = TF; c.border = BD
    if i in (9, 10): c.number_format = '#,##0.00'
ws.cell(tr, 8).alignment = Alignment(horizontal='center')
ws.cell(tr + 2, 1, 'الأرقام بالأزرق مدخلة من الدرايف، والإجماليات معادلات. التراس الخارجي غير مسقوف وغير محسوب في المساحة الصافية.').font = Font(name=F, size=9, color='666666')
W = [11, 13, 22, 12, 13, 22, 24, 14, 15, 13, 30]
for i, w in enumerate(W, 1): ws.column_dimensions[get_column_letter(i)].width = w
ws.row_dimensions[R0].height = 32; ws.freeze_panes = f'B{R0+1}'; ws.auto_filter.ref = f'A{R0}:K{last}'
rng = lambda col: f"'Net Area'!${col}${R0+1}:${col}${last}"
# summary
sm = wb.create_sheet('ملخص'); sm.sheet_view.rightToLeft = True
sm['A1'] = 'ملخص المساحات الصافية'; sm['A1'].font = Font(name=F, bold=True, size=14, color='1F362D')
sm['A2'] = 'كل الأرقام معادلات مرتبطة بشيت Net Area'; sm['A2'].font = Font(name=F, size=9, color='666666')
def table(r, title, key_col, keys):
    hdr = [title, 'عدد الوحدات', 'المساحة الصافية م²', 'تراس خارجي م²', 'النسبة من الإجمالي']
    for i, h in enumerate(hdr, 1):
        c = sm.cell(r, i, h); c.font = Font(name=F, bold=True, color='FFFFFF'); c.fill = HF; c.border = BD; c.alignment = Alignment(horizontal='center', wrap_text=True)
    first = r + 1
    for j, k in enumerate(keys):
        rr = first + j
        sm.cell(rr, 1, k)
        sm.cell(rr, 2, f'=COUNTIF({rng(key_col)},A{rr})')
        sm.cell(rr, 3, f'=SUMIF({rng(key_col)},A{rr},{rng("I")})')
        sm.cell(rr, 4, f'=SUMIF({rng(key_col)},A{rr},{rng("J")})')
    lastr = first + len(keys) - 1; t = lastr + 1
    sm.cell(t, 1, 'الإجمالي'); sm.cell(t, 2, f'=SUM(B{first}:B{lastr})'); sm.cell(t, 3, f'=SUM(C{first}:C{lastr})'); sm.cell(t, 4, f'=SUM(D{first}:D{lastr})')
    for rr in range(first, t + 1):
        sm.cell(rr, 5, f'=IF($C${t}=0,0,C{rr}/$C${t})')
        for i in range(1, 6):
            c = sm.cell(rr, i); c.border = BD; c.font = Font(name=F, size=10, bold=(rr == t))
            if rr == t: c.fill = TF
        sm.cell(rr, 3).number_format = sm.cell(rr, 4).number_format = '#,##0.00;-#,##0.00;"-"'; sm.cell(rr, 5).number_format = '0.0%'
        sm.cell(rr, 2).alignment = Alignment(horizontal='center')
    return t + 3
r = table(4, 'الدور', 'B', [FLN[f] for f in order])
r = table(r, 'المرحلة (STG)', 'D', ['STG 1 T', 'STG 2', 'STG 3'])
cats = sorted({u['cat'] for u in U}, key=lambda c: -sum(u['net'] for u in U if u['cat'] == c))
r = table(r, 'النشاط', 'C', cats)
table(r, 'قناة التسويق', 'F', sorted({chan(u['id']) for u in U}))
for i, w in enumerate([26, 13, 18, 16, 16], 1): sm.column_dimensions[get_column_letter(i)].width = w
wb.save(OUT); print('saved', len(U), round(sum(u['net'] for u in U), 2))
