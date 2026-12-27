import secrets, time, unicodedata
DAY=86400
OVERLAP="Apple history no longer overlaps the last check. Review history to recover missing plays."
CLOSE="Play times are too close together. Review history to add these tracks."
def now(): return int(time.time())
def record(r=None):
    r=dict(r or {})
    for k in ['Apple','Last','Username','Issue']: r.setdefault(k,'')
    for k in ['Checked','Activity','LastPoll','Total']: r.setdefault(k,0)
    for k in ['Paused','PublishNowPlaying','LocalScan']: r.setdefault(k,False)
    r.setdefault('Head',None)
    for k in ['Window','Recent','Pending','Ledger']:
        r[k]=r.get(k) or []
    for p in r['Window']:
        if p.get('Decision')=='Experiment': p.update(Decision='Manual review',Dismissed=True)
    return r
def play(p):
    return dict(ID='',Key=secrets.token_urlsafe(12),Artist='',Album='',Title='',Art='',Seconds=0,Time=0,Done=False,Status='',Decision='',Before=0,First=0,Replaced=0,Batch=0,Dismissed=False)|p
def eligible(p): return bool(p.get('Artist') and p.get('Title') and p.get('Seconds',0)>30)
def duration(p): return p.get('Seconds') or 180
def threshold(p): return min((duration(p)+1)//2,240)
def connected(r): return bool(r['Apple'] and r['Last'])
def offline(r): return r['Issue'].startswith('Reconnect')
def interval(r,t):
    if r['Issue'].startswith('Apple Music is rate'): return 30
    if r['Pending'] or r['Issue'].startswith('Sync failed'): return 120
    return activity_interval(r,t)
def activity_interval(r,t):
    age=t-r['Activity']
    return 10 if age<600 else 120 if age<3600 else 600 if age<10800 else 1800 if age<DAY else 3600
def held(p,t):
    return eligible(p) and not p.get('Done') and not p.get('Dismissed') and (p.get('First') or p.get('Decision')=='Delivery uncertain') and p.get('Decision') not in ('','Observing','Estimated play','Possible match') and (not p.get('Time') or p['Time']>t-14*DAY)
def overlap(ids,head):
    if head is None:return None
    if not head:return len(ids)
    for i in range(len(ids)):
        n=min(len(ids)-i,len(head))
        if ids[i:i+n]==head[:n]:return i
    return None
def watch(r,tracks,t):
    if r['Head'] is None:r['Activity']=t
    if not tracks:
        if r['Head'] is None:r['Head']=[]
        r['Checked']=t
        return
    ids=[p['ID'] for p in tracks]
    head=r['Head']; old=r['Window']; prev=r['LastPoll']
    n=overlap(ids,head)
    if head is None or n is None:
        r['Activity']=t
        if head is not None:r['Issue']=OVERLAP
        r['Window']=[play(p) for p in tracks]
    else:
        new=[play(p) for p in tracks[:n]]
        retained=[]
        for j,p in enumerate(tracks[n:]):
            retained.append(old[j] if j<len(old) and old[j].get('ID')==p['ID'] else play(p))
        if retained:
            p=retained[0]
            if n:p['Replaced']=t
            if p.get('Decision')=='Observing' and not p.get('Done'):
                if not prev or t-prev>90:p['Decision']='Polling gap'
                elif n and t-p.get('Before',0)<threshold(p):p['Decision']='Likely skip'
                elif n and prev-p.get('First',0)<threshold(p):p['Decision']='Uncertain transition'
                elif t-p.get('First',0)>=threshold(p):
                    p['Decision']='Estimated play';r['Pending'].append(dict(p))
        if new:
            r['Activity']=t
            new[0]['Time']=t
            lengths=[duration(p) for p in new[1:]]
            anchor=retained[0] if retained and retained[0].get('Time') else None
            gap=t-anchor['Time'] if anchor else 0
            total=sum(lengths)+(duration(anchor) if anchor else 0)
            if anchor and gap<len(new):
                for p in new:p['Time']=0
                r['Issue']=CLOSE
            else:
                for i,p in enumerate(new[1:],1):
                    d=duration(p)
                    if anchor and gap<total:d=1+(gap-len(new))*(d-1)//max(1,total-len(new))
                    p['Time']=new[i-1]['Time']-d
            for p in new:
                p.update(Before=prev,First=t,Batch=n)
                p['Decision']='Already counted' if ledger_exact(p,r['Ledger']) else 'Ineligible' if not eligible(p) else 'Batch arrival' if n>1 else 'Time needed' if not p['Time'] else 'Observing'
        r['Window']=(new+retained+old[len(retained):])[:300]
    r['Head']=ids[:30];r['Checked']=r['LastPoll']=t

def norm(s):return ''.join(c for c in s.lower() if not c.isspace() and not unicodedata.category(c).startswith('P'))
def name(p):return norm(p.get('Artist','')),norm(p.get('Title',''))
def ledger_exact(p,ledger):
    return any((p.get('Key') and p['Key']==q.get('Key')) or (p.get('Time') and p['Time']==q.get('Time') and name(p)==name(q)) for q in ledger)
def match(plays,remote,ledger,t):
    ledger=[q for q in ledger if q.get('Time',0)>t-14*DAY]
    remote=[q for q in remote if q.get('Time',0)>t-14*DAY and not ledger_exact(q,ledger)]
    for p in plays:
        tm=p.get('Time',0)
        p['Status']='Already counted' if p.get('Done') or ledger_exact(p,ledger) else 'Observing' if p.get('Decision')=='Observing' else 'Ineligible' if not eligible(p) else 'Time needed' if not tm else 'Outside window' if tm<=t-14*DAY or tm>t else 'Missing'
        if p['Status']=='Time needed' and any(name(p)==name(q) for q in ledger):p['Status']='Possible match'
    pairs=sorted((abs(p['Time']-q['Time']),i,j) for i,p in enumerate(plays) if p.get('Time') for j,q in enumerate(remote) if name(p)==name(q) and abs(p['Time']-q['Time'])<=max(300,duration(p)))
    used=set();usedp=set()
    for d,i,j in pairs:
        if i in usedp or j in used:continue
        usedp.add(i);used.add(j)
        if plays[i]['Status']=='Missing':plays[i]['Status']='Already counted' if d<=30 else 'Possible match'
    for p in plays:
        if p['Status']!='Time needed':continue
        candidates=[q for j,q in enumerate(remote) if name(q)==name(p) and j not in used]
        if candidates:
            if len(candidates)==1 and sum(name(q)==name(p) for q in plays)==1 and sum(name(q)==name(p) for q in remote)==1:p.update(Status='Likely match',Time=candidates[0]['Time'])
            else:p['Status']='Possible match'
    anchors=[i for i,p in enumerate(plays) if p['Status'] in ('Already counted','Likely match') and p.get('Time')]
    for a,b in zip(anchors,anchors[1:]):
        mid=plays[a+1:b]
        if mid and all(p['Status']=='Time needed' for p in mid) and abs(plays[a]['Time']-plays[b]['Time']-sum(duration(p) for p in plays[a+1:b+1]))<=30:
            tm=plays[a]['Time']
            for p in mid:tm-=duration(p);p.update(Time=tm,Status='Missing')
def counted(r,p,sent=False):
    p.update(Done=True,Status='Already counted')
    for q in r['Window']:
        if q.get('Key')==p.get('Key'):q.update(p)
    if not ledger_exact(p,r['Ledger']):r['Ledger'].append({k:p.get(k) for k in ('Key','Title','Artist','Time')})
    if sent:r['Total']+=1;r['Recent'].insert(0,dict(p));r['Recent']=sorted(r['Recent'],key=lambda p:p.get('Time',0),reverse=True)[:30]
