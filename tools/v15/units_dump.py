import json,sys,collections
def units(p):
    t=open(p,encoding='utf8').read(); i=t.index('const UNITS=')+12
    return json.JSONDecoder().raw_decode(t[i:])[0]
A=units(sys.argv[1]); B={u['id']:u for u in units(sys.argv[2])}
out=[]
for u in A:
    b=B.get(u['id'])
    net=b.get('net') if b else None
    if net is None and u.get('parts'):
        ps=[B.get(p) for p in u['parts']]
        if all(p and p.get('net') is not None for p in ps): net=round(sum(p['net'] for p in ps),2)
    out.append(dict(id=u['id'],f=u['f'],cat=u['cat'],title=u['title'],area=u['area'],extra=u['extra'],status=u['status'],held=u['held'],net=net,parts=u.get('parts')))
json.dump(out,open(sys.argv[3],'w'),ensure_ascii=False)
print(len(out),collections.Counter((u['f'],u['status']) for u in out))
print('missing',[(u['id'],u['area'],u['parts']) for u in out if u['net'] is None])
print('B keys sample',[k for k in B if k.startswith('G04')])
