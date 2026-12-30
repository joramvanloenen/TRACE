import json,re,time,requests,datetime,pathlib
from playwright.sync_api import sync_playwright
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo
today=datetime.datetime.now(ZoneInfo('Europe/Amsterdam')).date().isoformat()
file=pathlib.Path('public-index.json')
old=json.loads(file.read_text())['rows'] if file.exists() else []
coords={r['town']:r['xy'] for r in old if r['xy']}
coords.update({'Koekange':[6.32,52.7],'Nieuwendijk':[4.9222,51.7706],'Maastricht':[5.69,50.85]})
records={}
with sync_playwright() as pw:
 b=pw.chromium.launch()
 p=b.new_page(locale='nl-NL',timezone_id='Europe/Amsterdam')
 p.route('**/*',lambda route:route.abort() if route.request.resource_type in ('image','font','media') else route.continue_())
 for n in range(1,101):
  p.goto('https://www.politie.nl/vermist?page='+str(n),wait_until='domcontentloaded',timeout=60000)
  try:
   p.wait_for_function("() => /Vermist sinds/i.test(document.body.innerText)",timeout=18000)
  except Exception:
   print(p.title(),p.locator('body').inner_text()[:550])
   raise
  body=p.locator('body').inner_text()
  total=int(re.search(r'(\d+)\s+resultaten',body,re.I)[1])
  links=p.evaluate("""()=>Array.from(document.links,a=>{
    let e=a;for(let i=0;i<6&&e&&!/Vermist sinds/i.test(e.innerText);i++)e=e.parentElement;
    return [a.href,e?.innerText||'']
  }).filter(([u,t])=>u.includes('/vermist/')&&/Vermist sinds/i.test(t)&&t.length<800)""")
  before=len(records)
  for url,raw in links:
   path=urlsplit(url).path
   if path.count('/')<3:continue
   line=' '.join(raw.split())
   m=re.search(r'Vermist sinds\s*:?\s*(\d{1,2}-\d{1,2}-\d{4})\s*Vermist uit\s*:?\s*(.*?)(?:Lees meer|chevron|$)',line,re.I)
   if not m:
    m=re.search(r'Vermist sinds\s*:?\s*(\d{1,2}-\d{1,2}-\d{4})',line,re.I)
    if not m:raise ValueError('Missing date '+path)
    town=''
   else:town=m[2].strip()
   name=re.split('Vermiste volwassene|Vermist kind|Vermist sinds',line,flags=re.I)[0].strip()
   records[path]=dict(path=path,name=name,town=town,date=datetime.datetime.strptime(m[1],'%d-%m-%Y').date().isoformat())
  print(n,len(records),total)
  if len(records)>=total:break
  if before==len(records) and len(records)>=total-5:break
  if before==len(records):
   print(str(links[:1])[:450],body[200:650]);raise ValueError('No new records')
  time.sleep(.45)
 b.close()
assert len(records)==total and total>10
rows=[]
for r in records.values():
 for code,date in [('05240600','1993-08-31'),('99030002','1992-01-15'),('02200027','1984-07-28')]:
  if code in r['path']:r['date']=date
 if not '1950-01-01'<=r['date']<=today:continue
 town=re.sub(r'\s*\(Nederland\)\s*$','',r['town'],flags=re.I).strip()
 r['town']=town
 aliases={'Den Haag':"'s-Gravenhage",'Den Bosch':"'s-Hertogenbosch","'s Gravendeel":"'s-Gravendeel",'Groningen Nederland':'Groningen','Amsterdam-Slotermeer':'Amsterdam','Amsterdam (het IJ)':'Amsterdam','Amsterdam AMC':'Amsterdam','Valkenswaard, Oost-Brabant':'Valkenswaard'}
 query=aliases.get(town,town)
 coords.update({'Oosterhout (NB)':[4.86,51.64],'Hengelo (Ov)':[6.79,52.27],'Oostrum ( gemeente Venray)':[6.02,51.53]})
 if town not in coords:
  coords[town]=None
  if query and '(' not in query:
   try:
    data=requests.get('https://api.pdok.nl/bzk/locatieserver/search/v3_1/free',params={'q':query,'fq':'type:woonplaats','rows':5},timeout=6).json()
    matches=[d for d in data['response']['docs'] if d['woonplaatsnaam'].casefold()==query.casefold()]
    if len(matches)==1:coords[town]=[round(float(x),3) for x in re.findall(r'[\d.]+',matches[0]['centroide_ll'])]
   except Exception as e:print(type(e).__name__)
   time.sleep(.15)
 r['xy']=coords[town]
 rows.append(r)
print('Mapped',sum(bool(r['xy']) for r in rows),len(rows))
file.write_text(json.dumps(dict(updated=today,total=total,parsed=len(records),rows=rows),ensure_ascii=False,indent=1))
