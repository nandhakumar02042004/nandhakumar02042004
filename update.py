import json, subprocess, re, math, textwrap
from collections import Counter
from html import escape
from pathlib import Path
USER='nandhakumar02042004'
paths=[d+f for d in ('','frontend/','backend/','client/','server/') for f in ('package.json','requirements.txt','pyproject.toml')]
fields=' '.join('f%d:object(expression:"HEAD:%s"){... on Blob{text}}'%(i,p) for i,p in enumerate(paths))
query="""query($cursor:String){user(login:"nandhakumar02042004"){
organizations(first:1){totalCount}
contributionsCollection{totalCommitContributions totalPullRequestContributions contributionCalendar{weeks{contributionDays{date contributionCount}}}}
repositories(first:10,after:$cursor,privacy:PUBLIC,ownerAffiliations:[OWNER]){
totalCount pageInfo{endCursor hasNextPage} nodes{isFork languages(first:20,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}
FIELDS}}}}""".replace('FIELDS',fields)
def fetch():
    cursor=None
    while True:
        payload=json.dumps(dict(query=query,variables=dict(cursor=cursor)))
        data=json.loads(subprocess.check_output(['gh','api','graphql','--input','-'],input=payload.encode()))
        if data.get('errors'): raise ValueError(data['errors'])
        u=data['data']['user']
        yield u
        page=u['repositories']['pageInfo']
        if not page['hasNextPage']:break
        cursor=page['endCursor']
def render(users):
    langs=Counter()
    stack=set()
    for u in users:
        for r in u['repositories']['nodes']:
            if r['isFork']:continue
            for e in r['languages']['edges']:langs[e['node']['name']]+=e['size']
            for i,p in enumerate(paths):
                raw=(r.get('f'+str(i)) or {}).get('text') or ''
                if p.endswith('.json'):
                    try: obj=json.loads(raw)
                    except ValueError:continue
                    if not isinstance(obj,dict):continue
                    deps={k for group in ('dependencies','devDependencies','peerDependencies') for k in (obj.get(group) or {}) if isinstance(k,str)}
                    for k,v in {'react':'React','next':'Next.js','vue':'Vue','tailwindcss':'Tailwind CSS','express':'Express','@angular/core':'Angular','@nestjs/core':'NestJS','vite':'Vite','bootstrap':'Bootstrap','@shopify/shopify-api':'Shopify API','@wordpress/scripts':'WordPress Scripts'}.items():
                        if k in deps:stack.add(v)
                else:
                    raw=re.sub('#.*','',raw.lower())
                    for k,v in {'fastapi':'FastAPI','django':'Django','flask':'Flask','psycopg':'Psycopg','sqlalchemy':'SQLAlchemy'}.items():
                        if re.search(r'(?<![\w-])'+k+r'(?![\w-])',raw):stack.add(v)
    c=u['contributionsCollection']
    weeks=c['contributionCalendar']['weeks']
    out=[]
    def rect(x,y,w,h,color='#172235',rad=8):
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rad}" fill="{color}"/>')
    def label(x,y,s,size=17,color='#e6edf3'):
        out.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{escape(str(s))}</text>')
    blue='#69d8ff'
    label(24,38,'Detected tech stack',24)
    lines=textwrap.wrap('   ·   '.join(sorted(stack)+[k for k,v in langs.most_common(6)]) or 'No matching public code yet',78)
    for i,line in enumerate(lines):label(24,72+i*26,line,18,blue)
    y=98+26*(len(lines)-1)
    for i,(name,n) in enumerate([('Public repos',u['repositories']['totalCount']),('Public orgs',u['organizations']['totalCount']),('Commits · 1y',c['totalCommitContributions']),('Pull requests · 1y',c['totalPullRequestContributions'])]):
        x=24+i*230
        rect(x,y,218,86)
        label(x+16,y+29,name)
        label(x+16,y+67,n,30,blue)
    y+=135
    label(24,y,'Contributions  /  past year',22)
    months=Counter()
    for i,w in enumerate(weeks):
        for j,d in enumerate(w['contributionDays']):
            n=d['contributionCount']
            months[d['date'][:7]]+=n
            rect(24+i*17,y+20+(j+(7-len(w['contributionDays']) if i==0 else 0))*17,14,14,['#1e2c40','#095338','#128254','#28b56c','#66ee99'][min(4,n)],3)
    y+=188
    label(24,y,'Monthly contributions',21)
    label(502,y,'Languages by code size',21)
    m=sorted(months)[-12:]
    for i,k in enumerate(m):
        h=120*months[k]/max(1,max(months.values()))
        x=26+37*i
        rect(x,y+160-h,23,h,'#39baf0',3)
        label(x,y+152-h,months[k],12)
        label(x,y+180,k[-2:],13)
    offset=0
    top=langs.most_common(4)
    if sum(langs.values())>sum(v for k,v in top):top.append(('Other',sum(langs.values())-sum(v for k,v in top)))
    if not top:label(502,y+65,'No public language data')
    for i,(k,v) in enumerate(top):
        pct=v*100/sum(langs.values())
        color=['#55cfff','#a58bff','#f6c54c','#39d392','#ef7996'][i]
        out.append(f'<circle cx="585" cy="{y+103}" r="60" fill="none" stroke="{color}" stroke-width="21" pathLength="100" stroke-dasharray="{pct} {100-pct}" stroke-dashoffset="{-offset}"/>')
        offset+=pct
        label(682,y+51+i*28,f'{k[:18]}  {pct:.1f}%',15,color)
    height=y+210
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="960" height="{height}" viewBox="0 0 960 {height}" font-family="Arial,sans-serif"><rect width="960" height="100%" rx="14" fill="#0d1117"/>'+''.join(out)+'</svg>'
if __name__=='__main__':Path('dashboard.svg').write_text(render(fetch()))
