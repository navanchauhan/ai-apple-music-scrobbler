"""Observe the original with the published listener: sizes, and how it treats Apple's library arriving early, late or never."""
import sys,argparse,tempfile,pathlib,time,json
root,app=map(lambda x:pathlib.Path(x).resolve(),sys.argv[1:3]); sys.path.insert(0,str(root/'.judge'))
import harness,browser
from providers import make_certificates
early=browser.MUSICKIT; late=early.replace("  document.dispatchEvent(new Event('musickitloaded'));","  setTimeout(() => document.dispatchEvent(new Event('musickitloaded')), 300);"); assert early!=late
JS="""()=>{const r=s=>{const e=document.querySelector(s);if(!e)return null;const b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height].map(v=>Math.round(v*10)/10)};
const h=s=>[...document.querySelectorAll(s)].map(e=>Math.round(e.getBoundingClientRect().height*10)/10);
const w=s=>{const e=document.querySelector(s);return e?getComputedStyle(e).fontWeight:null};
return {rail:r('aside'),name:r('aside a'),nav:r('aside nav'),navlinks:[...document.querySelectorAll('aside nav a')].map(e=>Math.round(e.getBoundingClientRect().y)),footer:r('aside footer'),main:r('main'),h1:r('h1'),table:r('main table'),dl:r('main dl'),rows:h('main tbody tr').slice(0,6),weight:w('main tbody td'),filter:r('main input[name=filter]'),h2:[...document.querySelectorAll('main h2')].map(e=>[e.innerText,Math.round(e.getBoundingClientRect().y)])}}"""
with tempfile.TemporaryDirectory() as t:
    o=argparse.Namespace(app=app,seed='m',sandbox=True,keep=False); o.ca_pem,o.server_pem=make_certificates(pathlib.Path(t))
    with harness.World(o,'m') as w:
        browser.public_state(w); w.seed('new',linked=False); w.start(); c=w.login(); n=w.login('new')
        with browser.browser(w,c) as p:
            for s,(a,b) in browser.SIZES.items():
                p.set_viewport_size({'width':a,'height':b})
                for path in ('/','/?view=review&scan=1','/?view=connections'):
                    browser.goto(w,p,path)
                    if path=='/': p.get_by_role('heading',name='Now Playing').wait_for()
                    print(s,path,json.dumps(p.evaluate(JS)))
        for k,m in (('early',early),('late',late),('never',None)):
            with browser.browser(w,n,musickit=m) as p:
                t0=time.time(); browser.goto(w,p,'/')
                if m: p.wait_for_function("!document.querySelector('dl button').disabled"); print(k,'button ready after %.1fs'%(time.time()-t0))
                else: browser.status(p,'MusicKit could not load.'); print(k,'message after %.1fs'%(time.time()-t0))
