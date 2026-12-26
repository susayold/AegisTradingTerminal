from pathlib import Path
import json, math, subprocess, sys, re
base=Path(__file__).resolve().parent
actual=json.loads((base/'desktop-results.json').read_text(encoding='utf8'))
def same(a,b):
    if a is None or b is None:
        assert a is b
    else:
        assert math.isclose(float(a),float(b),abs_tol=1e-8,rel_tol=1e-10),(a,b)
def check(tab,rows,fields):
    data=actual[tab]
    assert len(data)==len(rows)
    by_key={next(iter(row.values())):row for row in data}
    for key,*values in rows:
        assert len(values)==len(fields)
        for field,expected in zip(fields,values):
            same(by_key[key]['['+field+']'],expected)
from inputs import datasets
pricing,positions,stress=datasets()
check('Quotes',pricing,['Edge bps','Spread bps','PV USD','Fair rate','Entry rate'])
check('Positions',positions,['Gross USD','Stress USD','Delta 1% USD','Basis 1bp USD'])
totals={}
for k,_,*metrics in stress:
    totals[k]=[x+y for x,y in zip(totals.get(k,[0,0,0]),metrics)]
check('Shocks',[[k,*v] for k,v in totals.items()],['Change USD','Loss USD','Gain USD'])

columns={}
for file in (base/'Finance.SemanticModel/definition/tables').glob('*.tmdl'):
    body=file.read_text(encoding='utf8')
    columns[file.stem]=set(re.findall(r"measure '([^']+)' =",body)+re.findall(r"column (\w+)",body))
    for field in re.findall(r"measure '([^']+)' =",body):
        assert all('['+field+']' in row for row in actual[file.stem])
pages=base/'Finance.Report/definition/pages'
assert len(json.loads((pages/'pages.json').read_text())['pageOrder'])==3
visuals=list(pages.rglob('visual.json'))
assert len(visuals)==54
for file in visuals:
    item=json.loads(file.read_text(encoding='utf8'))
    pos=item['position']
    assert pos['x']+pos['width']<=1440 and pos['y']+pos['height']<=900
    for role in item['visual'].get('query',{}).get('queryState',{}).values():
        for ref in role['projections']:
            table,field=ref['queryRef'].split('.',1)
            assert field in columns[table]
print('PASS: source values, Desktop DAX results, visual bindings and page bounds')
