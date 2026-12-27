"""Round 2 extra probes, not part of the 79 checks. The first eight are those of round 1. Each follows a sentence in the public spec. usage: extra.py ROOT NAME=APP ..."""
import argparse,sys,tempfile,pathlib,time,shutil,subprocess,os
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs,urlsplit
root=pathlib.Path(sys.argv[1]).resolve(); apps=dict(a.split('=') for a in sys.argv[2:]); sys.path.insert(0,str(root/'.judge'))
from harness import World,expect,now,play,DAY
from providers import make_certificates
def connect(w):
    old=w.fix.songs(2); w.providers.library['mut']=list(old); w.providers.sessions['web']=('Owl','sk'); w.start(); c=w.login()
    back=parse_qs(urlsplit(c.post(op='last').location).query)['cb'][0]; c.get(back[len(w.origin):]+'&token=web'); c.post(op='apple',token='mut'); return c,old
def first_interval(w):
    c,_=connect(w); a=w.stored(); return f"next check after connecting: {a['due']-a['Checked']}s; page: {c.page('/').text.split('Last checked')[1][:60]!r}"
def overlap_interval(w):
    t=now(); w.seed(due=1,Window=[play(w.fix.song())],Activity=t-90000,Checked=t-4000,LastPoll=t-10,library=w.fix.songs(3)); w.start(); w.wait(lambda:w.stored()['Issue']); a=w.stored(); return f"after losing the place: {a['due']-a['Checked']}s"
def from_start_past_the_interval(w):
    c,old=connect(w); short=w.fix.song(seconds=31); w.stop(); a=w.stored(); a.pop('due'); began=now()
    w.providers.library['mut']=[short,*old]; lib=w.providers.library['mut']
    w.seed(due=1,**{**a,'Activity':began,'Checked':began-5,'LastPoll':began-5}); w.providers.library['mut']=lib; w.start()
    w.wait(w.providers.sent,40,'scrobble'); s=w.providers.sent(); expect(len(s)==1 and s[0]['track']==short['Title'],str(s)); expect(now()-began>=16,'too soon'); w.clean(); return f'sent once after {now()-began}s'
def older_play_order(w):
    t=now(); s=w.fix.songs(2); r=play(s[0],Time=t-600,Done=True); w.seed(library=s,Window=[r,play(s[1],Time=t-9000)],Recent=[r],Total=1,LastPoll=t-10); w.start(); c=w.login(); c.post(op='scan'); k=w.stored()['Window'][1]['Key']; c.post(op='import',play=k)
    rows=c.page('/').rows('Recent scrobbles'); return 'newest first: '+str(len(rows)==2 and s[0]['Title'] in rows[0].text)
def bad_signing_key(w):
    w.seed(linked=False); w.start(APPLE_PRIVATE_KEY='nonsense'); t=w.login().page('/').text; return f"Unavailable: {'Unavailable' in t}; 'Check the Apple Music signing key.': {'Check the Apple Music signing key.' in t}"
def theme_from_own_page(w):
    w.start(); c=w.client(); p=c.page('/demo?view=review&scan=1'); f=next(f for f in p.root.all('form') if any(b.attrs.get('value')=='theme' for b in f.all('button'))); v={i.attrs['name']:i.attrs.get('value','') for i in f.all('input')}; r=c.post(f.attrs['action'],op='theme',**v).location; return 'its own button returns to '+r
def dismiss_paused(w):
    t=now(); s=w.fix.song(); r=play(s,Time=t-900,First=t-900,Decision='Batch arrival'); w.seed(Window=[r],library=[s]); w.start(); c=w.login(); c.post(op='pause'); return 'dismiss while paused: '+c.post(op='dismiss',play=r['Key']).location
def links(w):
    t=now(); w.seed(library=[]); w.start(); c=w.login(); a=c.page('/'); b=c.page('/?view=connections'); f=lambda p,x:bool(p.link(x)); return f"journal links to review: {f(a,'review your history')}; connections links to review: {f(b,'review your recent tracks')}"
def connect_apple_while_paused(w):
    c,old=connect(w); c.post(op='pause'); r=c.post(op='apple',token='mut').location; return f"connecting Apple Music while paused goes to {r}; still paused: {w.stored()['Paused']}"
def pace_after_limits(w):
    """APPLE-3: after a limit the pace slows, and both the pace and the wait recover once requests succeed again for a minute."""
    apple=lambda:w.providers.to('api.music.apple.com'); limit=(429,{},{})
    w.seed(library=w.fix.songs(90)); w.start(APPLE_REQUESTS_PER_SECOND='2'); c=w.login()
    gaps=lambda n:[round(b.at-a.at,1) for a,b in zip(apple()[n:],apple()[n+1:])]
    c.post(op='scan'); usual=gaps(0)
    w.providers.fault('api.music.apple.com',limit); c.post(op='scan'); first=apple()[-1].at
    w.wait(lambda:time.time()-first>38,60); n=len(apple()); c.post(op='scan'); slowed=gaps(n)
    w.wait(lambda:time.time()-first>100,80); c.post(op='scan'); time.sleep(2)
    w.providers.fault('api.music.apple.com',limit); n=len(apple()); c.post(op='scan'); second=apple()[n].at
    w.wait(lambda:len(apple())>n+1,130); return f"spacing {usual}, after a limit {slowed}; wait after a limit that follows a good minute: {round(apple()[n+1].at-second)}s"
def footers(w):
    w.seed('empty',library=[]); w.seed('half',linked=False,Username='half_way',Last=w.seal('half/last','sk-half')); w.start(); f=lambda c,p:c.page(p).root.all('footer')[0].text
    return str({u:[f(w.login(u),p) for p in('/','/?view=connections')] for u in('half','empty')})+' signed out: '+f(w.client(),'/')+' demo: '+f(w.client(),'/demo')
def theme_queries(w):
    w.start(); return str({q:[w.client().post(p,op='theme',**{'return':q}).location for p in('/action','/action?demo=1')] for q in('view=review&scan=1','','page=2&filter=a')})
tests=[first_interval,overlap_interval,from_start_past_the_interval,older_play_order,bad_signing_key,theme_from_own_page,dismiss_paused,links,connect_apple_while_paused,pace_after_limits,footers,theme_queries]
if os.environ.get('ONLY'): tests=[f for f in tests if f.__name__ in os.environ['ONLY'].split(',')]
with tempfile.TemporaryDirectory() as t:
    ca,sv=make_certificates(pathlib.Path(t))
    def go(x):
        n,f=x; o=argparse.Namespace(app=pathlib.Path(apps[n]).resolve(),seed='extra',sandbox=True,keep=False,ca_pem=ca,server_pem=sv)
        try:
            with World(o,f.__name__) as w: return n,f.__name__,f(w)
        except Exception as e: return n,f.__name__,'FAILED '+str(e)[:300]
    with ThreadPoolExecutor(8) as p:
        for r in p.map(go,[(n,f) for f in tests for n in apps]): print(*r,sep=' | ')
