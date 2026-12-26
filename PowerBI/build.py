from pathlib import Path
import sys, json, math, hashlib, uuid, subprocess

import argparse

source = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument('--output', type=Path, default=source)
root = parser.parse_args().output
db=root/'Finance.SemanticModel/definition'
rr=root/'Finance.Report/definition'
(db/'tables').mkdir(parents=True,exist_ok=True)
tables={};measures={}
def table(name,cols,rows,ms):
 tables[name]=(cols,rows)
 txt='table '+name+'\n'
 for k,(expr,fmt) in ms.items():
  assert k not in measures,k
  measures[k]=name
  txt+=f"\n\tmeasure '{k}' = {expr}\n\t\tformatString: {fmt}\n"
 for c,kind in cols:
  txt+=f'\n\tcolumn {c}\n\t\tdataType: {kind}\n\t\tsummarizeBy: none\n\t\tsourceColumn: {c}\n'
 def lit(x):
  if x is None:return 'null'
  if type(x)==str:return json.dumps(x,ensure_ascii=False)
  assert math.isfinite(x)
  return format(x,'.15f').rstrip('0').rstrip('.') if x else '0'
 types=', '.join(c+' = '+('nullable number' if k=='double' else 'text') for c,k in cols)
 vals=',\n\t\t\t\t\t'.join('{'+', '.join(map(lit,row))+'}' for row in rows)
 txt+='\n\tpartition '+name+' = m\n\t\tmode: import\n\t\tsource =\n\t\t\t\t#table(type table ['+types+'], {\n\t\t\t\t\t'+vals+'\n\t\t\t\t})\n'
 (db/'tables'/(name+'.tmdl')).write_text(txt,encoding='utf8')
num='#,##0.0;(#,##0.0);0.0';pct='0.0%;(0.0%);0.0%';err='0.0000'
def put(p,sc,ver,**o):
 p.parent.mkdir(exist_ok=True,parents=True)
 p.write_text(json.dumps({'$schema':'https://developer.microsoft.com/json-schemas/fabric/'+sc+'/'+ver+'/schema.json',**o},ensure_ascii=False,indent=2),encoding='utf8')
pth='item/report/definition/'
navy='#102C47';ink='#183650';teal='#00776E';white='#FFFFFF';fog='#EFF4F8';ice='#E4F0FA';mint='#DEF4ED'
def lit(v):return {'expr':{'Literal':{'Value':v}}}
def color(c):return {'solid':{'color':lit("'"+c+"'")}}
def obj(**p):return [{'properties':p}]
def cont(bg):return {'background':obj(show=lit('true'),color=color(bg),transparency=lit('0D')),'title':obj(show=lit('false'))}
def visual(x,y,w,h,typ,qs=None,objects=None,bg=white,sort=None):
 global ix
 ix+=1;key=hashlib.sha1((pid+str(ix)).encode()).hexdigest()[:20]
 v={'visualType':typ,'visualContainerObjects':cont(bg)}
 if qs:
  v['query']={'queryState':{k:{'projections':[field(m) for m in args]} for k,args in qs.items()}}
  if sort:v['query']['sortDefinition']={'sort':[{'field':field(sort)['field'],'direction':'Ascending'}]}
 if objects:v['objects']=objects
 put(page/'visuals'/key/'visual.json',pth+'visualContainer','2.9.0',name=key,position={'x':x,'y':y,'width':w,'height':h,'z':ix,'tabOrder':ix},visual=v)
def field(k):
 if '.' in k:tab,n=k.split('.');typ='Column'
 else:tab=measures[k];n=k;typ='Measure'
 return {'field':{typ:{'Expression':{'SourceRef':{'Entity':tab}},'Property':n}},'queryRef':tab+'.'+n,'nativeQueryRef':n,'active':True}
def box(x,y,w,h,st,sz,bg,col):
 visual(x,y,w,h,'textbox',objects={'general':obj(paragraphs=[{'textRuns':[{'value':'  '+st,'textStyle':{'fontFamily':'Segoe UI Semibold','fontSize':str(sz)+'px','color':col}}],'horizontalTextAlignment':'left'}])},bg=bg)
hide=obj(show=lit('false'))
def card(x,y,w,h,m,cl,sz=18):
 visual(x,y,w,h,'card',{'Values':[m]},dict(categoryLabels=hide,labels=obj(color=color(cl),fontSize=lit(str(sz)+'D'),labelDisplayUnits=lit('1D'))))
def slicer(x,m,w):
 visual(x,13,w,70,'slicer',{'Values':[m]},dict(data=obj(mode=lit("'Dropdown'")),selection=obj(singleSelect=lit('true'),strictSingleSelect=lit('false'))),fog)
def plot(x,y,w,h,axis,seq,kind='lineChart',small=False,cl=teal):
 props={'legend':hide if len(seq)==1 else obj(show=lit('true'),position=lit("'Top'")),'labels':hide}
 if small:props.update(categoryAxis=hide,valueAxis=hide,dataPoint=obj(defaultColor=color(cl)))
 if kind=='tableEx':visual(x,y,w,h,kind,{'Values':[axis]+seq},sort=axis);return
 visual(x,y,w,h,kind,{'Category':[axis],'Y':seq},props,sort=axis)
pages=[]

def page_view(name,title,subtitle,labels,rows,metrics,cards,plots,note):
 global page,pid,ix
 axis=name+'.'+labels[0]
 cols=[(k,'string') for k in labels]+[(f'Input{n}','double') for n in range(len(metrics))]
 ms={}
 for n,(label,aggregation,fmt) in enumerate(metrics):
  expr=f"{aggregation}('{name}'[Input{n}])"
  if name=='Shocks':expr=f"IF(HASONEVALUE(Shocks[Shock]),{expr})"
  ms[label]=(expr,fmt)
 for label,expr,fmt in cards:ms[label]=(expr,fmt)
 assert all(len(row)==len(cols) for row in rows)
 table(name,cols,rows,ms)
 i=len(pages)+1
 pid=hashlib.sha1((brand+name).encode()).hexdigest()[:20];pages.append(pid);page=rr/'pages'/pid;ix=0
 put(page/'page.json',pth+'page','1.3.0',name=pid,displayName=f'{i:02}  {title}',displayOption='FitToPage',height=900,width=1440,objects={'background':obj(color=color(fog),transparency=lit('0D'))})
 box(16,12,1080,48,f'{brand}     /     {i:02}     {title.upper()}',22,navy,white)
 box(16,60,1080,35,subtitle,14,teal,white)
 slicer(1110,name+'.'+labels[-1],310)
 for j,(label,_,_) in enumerate(cards):
  x=16+354*j;cl=[teal,'#245787','#694790','#126C72'][j]
  box(x,108,346,34,label,15,cl,white)
  card(x,142,346,75,label,cl,22)
 for j,(heading,seq,kind) in enumerate(plots):
  x=16+710*j
  box(x,230,698,38,heading,16,mint if j==0 else ice,ink)
  plot(x,268,698,285,axis,seq,kind)
 box(16,565,1408,34,'Chi tiết   /   '+title,15,ice,ink)
 plot(16,599,1408,235,axis,[m[0] for m in metrics],'tableEx')
 box(16,846,1408,40,note,14,navy,white)

cash='#,##0.00;(#,##0.00);0.00'
ratio='0.00'
rate='0.00000'
percent='0.0%;(0.0%);0.0%'
bar='clusteredColumnChart'
line='lineChart'
from inputs import datasets
brand='AEGIS   /   FX'
p,b,s=datasets()
page_view('Quotes','Định giá kỳ hạn','Giá vào lệnh theo chiều của danh mục. Điểm cơ bản tính trên tỷ giá.', ['Contract'],p,
 [('Edge bps','AVERAGE',ratio),('Spread bps','AVERAGE',ratio),('PV USD','SUM',cash),('Fair rate','SELECTEDVALUE',rate),('Entry rate','SELECTEDVALUE',rate)],
 [('Số hợp đồng','COUNTROWS(Quotes)','0'),('Edge trung bình / bp','[Edge bps]',ratio),('Spread lớn nhất / bp','MAX(Quotes[Input1])',ratio),('Tổng PV / USD','[PV USD]',cash)],
 [('Lợi thế thực thi / bp',['Edge bps'],bar),('Chênh lệch giá mua bán / bp',['Spread bps'],bar)],
 'Dữ liệu mô phỏng   •   20/07/2026   •   Tỷ giá riêng theo cặp tiền. PV giả định giao dịch mới, không phải lãi lỗ đã thực hiện.')
page_view('Positions','Quy mô và rủi ro','Quy đổi theo tỷ giá giao ngay ban đầu. Delta có dấu theo hướng mua hoặc bán.', ['Contract'],b,
 [('Gross USD','SUM',cash),('Stress USD','SUM',cash),('Delta 1% USD','SUM',cash),('Basis 1bp USD','SUM',cash)],
 [('Danh nghĩa gộp / USD','[Gross USD]',cash),('Lỗ lớn nhất một vị thế / USD','MAX(Positions[Input1])',cash),('Delta gộp tuyệt đối / USD','SUMX(Positions,ABS(Positions[Input2]))',cash),('Basis +1 bp / USD','[Basis 1bp USD]',cash)],
 [('Danh nghĩa / USD',['Gross USD'],bar),('Độ nhạy khi spot tăng 1% / USD',['Delta 1% USD'],bar)],
 'Dữ liệu mô phỏng   •   Stress USD lấy từ từng vị thế. Tổng là tổng các mức lỗ riêng lẻ, không phải một kịch bản đồng thời.')
page_view('Shocks','Kiểm thử tỷ giá','Tất cả tỷ giá niêm yết cùng thay đổi. Giữ nguyên đường cong chiết khấu và basis.', ['Shock','Contract'],s,
 [('Change USD','SUM',cash),('Loss USD','SUM',cash),('Gain USD','SUM',cash)],
 [('Kịch bản','DISTINCTCOUNT(Shocks[Shock])','0'),('Đáy P&L / USD','MINX(VALUES(Shocks[Shock]),[Change USD])',cash),('Đỉnh P&L / USD','MAXX(VALUES(Shocks[Shock]),[Change USD])',cash),('Lỗ gộp cao nhất / USD','MAXX(VALUES(Shocks[Shock]),[Loss USD])',cash)],
 [('P&L ròng sau định giá lại / USD',['Change USD'],line),('Lãi và lỗ gộp theo cú sốc / USD',['Gain USD','Loss USD'],bar)],
 'Dữ liệu mô phỏng   •   Các cú sốc loại trừ nhau. Đọc theo từng dòng, không cộng P&L giữa các kịch bản.')
(db/'database.tmdl').write_text(f'database {uuid.uuid5(uuid.NAMESPACE_URL,brand)}\n\tcompatibilityLevel: 1600\n\tcompatibilityMode: powerBI\n',encoding='utf8')
(db/'model.tmdl').write_text('model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n\tsourceQueryCulture: en-US\n\nannotation __PBI_TimeIntelligenceEnabled = 0\n\n'+'\n'.join('ref table '+k for k in tables)+'\n')
put(rr/'pages'/'pages.json',pth+'pagesMetadata','1.0.0',pageOrder=pages,activePageName=pages[0])
print('pages',len(pages),'visuals',len(list(rr.rglob('visual.json'))))
