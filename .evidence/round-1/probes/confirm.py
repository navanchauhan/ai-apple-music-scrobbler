import sys,argparse,tempfile,pathlib,json
root,app=map(lambda x:pathlib.Path(x).resolve(),sys.argv[1:3]); sys.path.insert(0,str(root/'.judge'))
import harness,browser
from harness import now,play
from providers import make_certificates
C="s=>{const e=document.querySelector(s);if(!e)return null;const c=getComputedStyle(e);return [c.color,c.fontSize,c.fontFamily.split(',')[0],c.fontStyle,c.textAlign,c.fontWeight].join(' ')}"
with tempfile.TemporaryDirectory() as t:
    o=argparse.Namespace(app=app,seed='c',sandbox=True,keep=False); o.ca_pem,o.server_pem=make_certificates(pathlib.Path(t))
    with harness.World(o,'c') as w:
        browser.public_state(w); s=w.fix.song(); w.seed('old',Window=[play(s)],library=[s],Activity=now()-200000,LastPoll=now()-10)
        w.seed('empty',library=[]); w.seed('half',linked=False,Username='half_way',Last=w.seal('half/last','sk-half')); w.start()
        c=w.login('old'); c.post(op='pause'); c.post(op='resume'); a=w.stored('old'); print('after resume, next check in',a['due']-a['Checked'])
        f=lambda c,p:c.page(p).root.all('footer')[0].text
        for u in('half','empty'): print(u,[f(w.login(u),p) for p in('/','/?view=connections')])
        print('signed out',f(w.client(),'/'),'| demo',f(w.client(),'/demo'))
        for q in('view=review&scan=1','view=connections','','page=2&filter=a'):
            print(repr(q),[w.client().post(p,op='theme',**{'return':q}).location for p in('/action','/action?demo=1')])
        e=w.login('empty').page('/'); print('link',e.link('review your history').attrs['href'],w.login('empty').page('/?view=connections').link('review your recent tracks').attrs['href'])
        with browser.browser(w,w.login()) as p:
            browser.goto(w,p,'/'); p.get_by_role('heading',name='Now Playing').wait_for()
            for q in('main h1','main h2','table thead th','tbody td:nth-child(1)','tbody td:nth-child(3)','tbody td:nth-child(4) time'): print(q,p.evaluate(C,q))
            browser.goto(w,p,'/?view=review&scan=1')
            for q in('tbody td:nth-child(1) label','tbody td:nth-child(2)','tbody td:nth-child(3)'): print('review',q,p.evaluate(C,q))
            print([(x.inner_text()[:50],x.evaluate("e=>getComputedStyle(e).fontSize+' '+getComputedStyle(e).fontStyle+' '+getComputedStyle(e).color")) for x in p.locator('main p').all()])
