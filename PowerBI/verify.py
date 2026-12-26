"""Compare grouped Desktop results, rebuilt definitions and the published ZIP."""
import json
import math
from decimal import Decimal
from numbers import Real
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile

base = Path(__file__).resolve().parent
actual = json.loads((base / 'desktop-results.json').read_text(encoding='utf8'))
columns = {}
coverage = set()


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def same(a, b):
    if a is None or b is None:
        return a is b
    return all(isinstance(x, (Real, Decimal)) and not isinstance(x, bool) and math.isfinite(x) for x in (a, b)) and (
        math.isclose(a, b, abs_tol=1e-8, rel_tol=1e-10)
    )


def check(tab, group, rows, fields):
    data = actual[tab]
    by_key = {row[group]: row for row in data}
    require(len(by_key) == len(data) == len(rows) > 0 and
            set(by_key) == {row[0] for row in rows}, f'{tab}: invalid groups')
    model = base / 'Finance.SemanticModel/definition/tables' / (tab + '.tmdl')
    body = model.read_text(encoding='utf8')
    measures = re.findall(r"measure '([^']+)' =", body)
    require(len(fields) == len(measures) == len(set(fields)) and set(fields) == set(measures),
            f'{tab}: measure coverage changed')
    coverage.update(fields)
    columns[tab] = set(fields + re.findall(r"column (\w+)", body))
    for key, *values in rows:
        require(len(values) == len(fields), (tab, key))
        for field, expected in zip(fields, values):
            value = by_key[key]['[' + field + ']']
            require(same(value, expected), (tab, key, field, value, expected))


from inputs import datasets
pricing,positions,stress=datasets()
check('Quotes', 'Quotes[Contract]',
      [[k,e,s,p,f,r,1,e,s,p] for k,e,s,p,f,r in pricing],
      ['Edge bps','Spread bps','PV USD','Fair rate','Entry rate',
       'Số hợp đồng','Edge trung bình / bp','Spread lớn nhất / bp','Tổng PV / USD'])
check('Positions', 'Positions[Contract]',
      [[k,g,s,d,b,g,s,abs(d),b] for k,g,s,d,b in positions],
      ['Gross USD','Stress USD','Delta 1% USD','Basis 1bp USD',
       'Danh nghĩa gộp / USD','Lỗ lớn nhất một vị thế / USD',
       'Delta gộp tuyệt đối / USD','Basis +1 bp / USD'])
totals={}
for k,_,*metrics in stress:
    totals[k]=[x+y for x,y in zip(totals.get(k,[0,0,0]),metrics)]
check('Shocks', 'Shocks[Shock]',
      [[k,c,l,g,1,c,c,l] for k,(c,l,g) in totals.items()],
      ['Change USD','Loss USD','Gain USD','Kịch bản','Đáy P&L / USD',
       'Đỉnh P&L / USD','Lỗ gộp cao nhất / USD'])

require(len(coverage) == 24, 'Incomplete DAX coverage')
require(set(actual) == set(columns), 'Unexpected Desktop tables')
pages = base / 'Finance.Report/definition/pages'
order = json.loads((pages / 'pages.json').read_text())['pageOrder']
require(len(set(order)) == len(order) == 3, 'Invalid page order')
for page in order:
    visuals = list((pages / page).rglob('visual.json'))
    require(len(visuals) == 18, page)
    for file in visuals:
        item = json.loads(file.read_text(encoding='utf8'))
        pos = item['position']
        for axis, size, limit in [('x', 'width', 1440), ('y', 'height', 900)]:
            require(0 <= pos[axis] < pos[axis] + pos[size] <= limit, file)
        for role in item['visual'].get('query', {}).get('queryState', {}).values():
            for ref in role['projections']:
                table, field = ref['queryRef'].split('.', 1)
                require(field in columns[table], ref)


def normalized(blob):
    return blob.replace(b'\r\n', b'\n')


def definitions(folder):
    return {p.relative_to(folder).as_posix() for p in folder.glob('Finance.*/definition/**/*')
            if p.is_file()}


with tempfile.TemporaryDirectory() as tmp:
    subprocess.run([sys.executable, str(base / 'build.py'), '--output', tmp], check=True)
    rebuilt = definitions(Path(tmp))
    static = {'Finance.Report/definition/' + name for name in ('version.json', 'report.json')}
    require(definitions(base) == rebuilt | static, 'Stale or missing definition files')
    for name in rebuilt:
        require(normalized((Path(tmp) / name).read_bytes()) ==
                normalized((base / name).read_bytes()), f'Rebuild differs: {name}')

expected_files = definitions(base) | {
    'README.md', 'Finance.pbip', 'desktop-results.json',
    'Finance.Report/definition.pbir', 'Finance.SemanticModel/definition.pbism',
}
with ZipFile(base.parent / 'PowerBI-review.zip') as archive:
    names = archive.namelist()
    require(len(names) == len(expected_files) and set(names) == expected_files,
            'Missing, duplicate or unexpected ZIP entries')
    for name in names:
        require(normalized(archive.read(name)) == normalized((base / name).read_bytes()),
                f'Stale ZIP entry: {name}')
print('PASS: 24 grouped DAX measures, 54 visuals, rebuilt definitions and ZIP')
