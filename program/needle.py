import sys,signal,concurrent.futures,zlib
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from http.cookies import SimpleCookie
from services import *
from pages import *
def encq(**kw):return urllib.parse.urlencode(kw)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*a):pass
    def setup(self):super().setup();self.connection.settimeout(15)
    def parse(self):
        self.cookies=SimpleCookie();self.cookies.load(self.headers.get('Cookie',''));self.outcookies=[]
        u=urllib.parse.urlsplit(self.path);self.pathonly=u.path;self.q={k:v[-1] for k,v in urllib.parse.parse_qs(u.query,keep_blank_values=True).items()}
        self.session=self.cookie('session') or {};self.id=self.session.get('id');self.night=self.cookies.get('edition') and self.cookies['edition'].value=='night'
    def cookie(self,purpose):
        try:
            d=json.loads(zlib.decompress(unb(unseal(app.key,self.cookies[purpose].value,'cookie/'+purpose))))
            return d['data'] if d['expires']>=now() else None
        except Exception:return None
    def setcookie(self,purpose,d,ttl):
        value=seal(app.key,b64(zlib.compress(json.dumps(dict(data=d,expires=now()+ttl),separators=(',',':')).encode())),'cookie/'+purpose) if ttl else ''
        self.outcookies.append(f'{purpose}={value}; Path=/; Max-Age={ttl}; HttpOnly; SameSite=Lax'+('; Secure' if app.url.startswith('https:') else ''))
    def response(self,status=200,body='',ctype='text/html; charset=utf-8',location=None,strict=False):
        self.send_response(status);self.send_header('Content-Type',ctype);self.send_header('Cache-Control','no-store');self.send_header('X-Frame-Options','DENY');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','strict-origin' if strict else 'same-origin')
        for c in self.outcookies:self.send_header('Set-Cookie',c)
        if location:self.send_header('Location',location)
        body=body.encode() if isinstance(body,str) else body
        self.send_header('Content-Length',str(len(body)));self.end_headers()
        if body:self.wfile.write(body)
    def redirect(self,url):self.response(303,location=url)
    def get_demo(self):return record(self.cookie('demo') or demo())
    def do_GET(self):
        try:self.parse();self.get()
        except Exception:
            try:self.response(500,'Request failed')
            except Exception:pass
    def get(self):
        p=self.pathonly;q=self.q
        if p in ('/','/demo'):
            r=self.get_demo() if p=='/demo' else app.load(self.id) if self.id else record()
            strict=bool(self.id and app.applekey and (not r['Apple'] or r['Issue']=='Reconnect Apple Music') and (not connected(r) or q.get('view')=='connections'))
            return self.response(body=render(app,r,p,q,self.night,bool(self.id),self.path),strict=strict)
        if p.startswith('/fonts/'):
            name=p.split('/')[-1]
            if name in ['abril.woff2','EBGaramond-Regular.woff2','EBGaramond-Bold.woff2','EBGaramond-Italic.woff2','EBGaramond-BoldItalic.woff2']:
                return self.response(body=(ROOT/'assets/fonts'/name).read_bytes(),ctype='font/woff2')
        if p in ('/style.css','/live.js','/kit.js'):
            return self.response(body=(Path(__file__).parent/p[1:]).read_bytes(),ctype='text/css' if p.endswith('.css') else 'application/javascript')
        if p=='/api/playing':
            if not self.id or not app.configured:return self.response(401)
            return self.playing()
        if p.startswith('/api/') and not app.configured:return self.redirect('/?setup=1')
        if p=='/api/login':
            s=secrets.token_urlsafe(24);self.setcookie('flow',s,600)
            return self.redirect('https://api.workos.com/user_management/authorize?'+encq(client_id=app.e['WORKOS_CLIENT_ID'],redirect_uri=app.url+'/api/callback',response_type='code',provider='authkit',state=s))
        if p=='/api/callback':
            state=self.cookie('flow');self.setcookie('flow',None,0)
            try:
                if not state or state!=q.get('state') or not q.get('code'):raise Error()
                status,b,_=app.request('https://api.workos.com/user_management/authenticate',dict(client_id=app.e['WORKOS_CLIENT_ID'],client_secret=app.e['WORKOS_API_KEY'],grant_type='authorization_code',code=q['code']),jsonbody=True)
                id=b['user']['id'];sid=json.loads(unb(b['access_token'].split('.')[1]))['sid']
                if status!=200 or not id or not sid:raise Error()
                self.setcookie('session',dict(id=id,sid=sid),7*DAY);return self.redirect('/')
            except Exception:self.setcookie('session',None,0);return self.redirect('/?notice=auth')
        if p=='/api/last/callback':
            f=self.cookie('lastflow');self.setcookie('lastflow',None,0)
            if not f or not self.id or f.get('id')!=self.id or f.get('state')!=q.get('state') or not q.get('token'):return self.redirect('/?notice=auth')
            lock=app.lock_for(self.id)
            if not lock.acquire(False):return self.redirect('/?notice=busy')
            try:
                b=app.last('auth.getSession',dict(token=q['token']))['session'];r=app.load(self.id)
                if not b['key'] or not b['name']:raise Error()
                if r['Username'] and r['Username'].lower()!=b['name'].lower():return self.redirect('/?view=connections&notice=switch')
                r.update(Last=seal(app.key,b['key'],self.id+'/last'),Username=b['name'],Issue='');app.save(self.id,r);app.check(self.id,r)
                return self.redirect('/')
            except Exception:return self.redirect('/?notice=auth')
            finally:lock.release()
        return self.response(404,'Not found')
    def playing(self):
        r=app.load(self.id)
        if not connected(r) or r['Paused'] or offline(r):return self.response(204)
        t=now();p=None;cached=app.live.get(self.id)
        if cached and cached[0]>t:p=cached[1]
        elif not app.local():
            try:
                b=app.last('user.getRecentTracks',dict(user=r['Username'],sk=app.cred(self.id,r,'Last'),limit=1),5)['recenttracks']['track']
                if b and b[0].get('@attr',{}).get('nowplaying')=='true':
                    a=b[0];p=dict(Title=a['name'],Artist=a['artist']['#text'],Album=a.get('album',{}).get('#text',''),Art='')
                    for im in a.get('image',[]):
                        u=urllib.parse.urlsplit(im.get('#text',''));host=u.hostname or ''
                        if u.scheme=='https' and (host in ('lastfm.freetls.fastly.net','lastfm-img2.akamaized.net') or host.endswith('.last.fm')) and '2a96cbd8b46e442fc41c2b86b821562f' not in u.path:p['Art']=im['#text']
                    if not p['Art']:
                        p['Art']=next((q.get('Art','') for q in r['Window'] if name(q)==name(p) and q.get('Album')==p['Album']),'')
            except Exception:pass
            app.live[self.id]=(t+25,p)
        if p:return self.response(body=disc(p))
        p=r['Window'][0] if r['Window'] else {}
        if p.get('Time') and p.get('First') and t-p['First']<=120:
            live=p.get('Batch')==1 and p['First']-p.get('Before',0)<=30 and t-r['LastPoll']<=30 and t-p['Time']<duration(p) and not p.get('Replaced') and p.get('Decision') in ('Observing','Estimated play')
            return self.response(body=disc(p,'Now Playing' if live else 'Recently played',True))
        return self.response(204)
    def do_POST(self):
        try:
            self.parse()
            if self.headers.get('Origin')!=app.url:return self.response(403)
            n=int(self.headers.get('Content-Length','0'))
            if n>65536 or n<0:return self.response(400)
            if self.pathonly!='/action':return self.response(404)
            f=urllib.parse.parse_qs(self.rfile.read(n).decode(),keep_blank_values=True);v=lambda k:f.get(k,[''])[-1]
            op=v('op');demo_mode=self.q.get('demo')=='1';base='/demo' if demo_mode else '/'
            if op=='theme':
                raw=v('return')
                # Bare query string only; a query cannot choose a redirect origin.
                if any(ord(ch)<32 or ord(ch)==127 for ch in raw) or raw.startswith(('/', '?', '#')):raw=''
                target=base+('?' + raw if raw else '')
                self.outcookies.append('edition='+('day' if self.night else 'night')+'; Path=/; Max-Age=31536000; SameSite=Lax'+('; Secure' if app.url.startswith('https:') else ''));return self.redirect(target)
            if not demo_mode and not self.id:return self.redirect('/?notice=auth')
            if demo_mode:
                r=self.get_demo();target=self.action(r,op,v,f,base,True);self.setcookie('demo',r,3600);return self.redirect(target)
            lock=app.lock_for(self.id)
            if not lock.acquire(False):return self.redirect('/?notice=busy')
            try:
                r=app.load(self.id);target=self.action(r,op,v,f,base,False)
                return self.redirect(target)
            finally:lock.release()
        except Exception:
            try:self.redirect('/?notice=failed')
            except Exception:pass
    def action(self,r,op,v,f,base,demo_mode):
        fail=base+'?notice=failed';busy=base+'?notice=busy';review=base+'?view=review';conn=base+'?view=connections'
        save=lambda:None if demo_mode else app.save(self.id,r)
        if op=='logout' and not demo_mode:
            self.setcookie('session',None,0);return 'https://api.workos.com/user_management/sessions/logout?'+encq(session_id=self.session['sid'],return_to=app.url+'/')
        if op=='last' and not demo_mode:
            state=secrets.token_urlsafe(24);self.setcookie('lastflow',dict(state=state,id=self.id),600)
            return 'https://www.last.fm/api/auth/?'+encq(api_key=app.e['LASTFM_KEY'],cb=app.url+'/api/last/callback?state='+state)
        if op=='apple' and not demo_mode:
            token=v('token')
            if not token or len(token)>8192 or token in ('undefined','null'):return conn+'&notice=music-token'
            try:tracks=app.apple(token)
            except Error as x:return conn+'&notice='+('music-denied' if x.kind=='apple' else 'music-history')
            r['Apple']=seal(app.key,token,self.id+'/apple');r['Issue']=''
            if not r['Paused']:watch(r,tracks,now())
            save()
            if connected(r) and not r['Paused']:
                try:app.submit(self.id,r)
                except Exception:r['Issue']='Sync failed. Needle will retry automatically.';save()
            return base
        if op=='disconnect' and not demo_mode:
            if v('confirm')!='yes':return fail
            app.delete(self.id);return base
        if not connected(r) or offline(r):return fail
        if op in ('enable-playing','disable-playing') and not demo_mode:r['PublishNowPlaying']=op=='enable-playing';save();return conn
        if op=='pause':
            r.update(Paused=True,Head=None,Pending=[],LastPoll=0)
            for p in r['Window']:
                if p.get('Decision')=='Observing':p['Decision']='Paused'
            save();return base
        if op=='resume':
            r.update(Paused=False,Head=None,LastPoll=0);save()
            if not demo_mode:app.check(self.id,r)
            return base
        if op=='sync':
            if r['Paused'] or not demo_mode and now()-r['Checked']<30:return busy
            if demo_mode:r['Checked']=now();return base+'?notice=demo'
            app.check(self.id,r);return base
        if op=='scan':
            if r['Paused'] or r['Pending']:return busy
            if not demo_mode and not app.check(self.id,r,True):return fail
            return review+'&scan=1'
        if op=='dismiss':
            changed=False
            for p in r['Window']:
                if p['Key'] in f.get('play',[]) and held(p,now()):p['Dismissed']=True;changed=True
            save();return review+'&scan=1'+('' if changed else '&notice=no-held')
        if op=='import':
            if r['Paused'] or r['Pending']:return busy
            if not demo_mode:
                if (app.local() or r['LocalScan']) and v('local-check')!='yes':return review+'&scan=1&notice=local-check'
                r['Issue']=''
                try:app.compare_stored(self.id,r,now())
                except Exception as x:
                    r['Issue']='Reconnect Last.fm' if getattr(x,'kind','')=='last' else 'Sync failed. Needle will retry automatically.'
                    save();return review
                save()
                if app.local() and v('local-check')!='yes':return review+'&scan=1&notice=local-check'
                if r['Issue']:return review
                if r['Pending']:return busy
            keys=f.get('play',[]);selected=[];ticks=set()
            invalid=review+'&notice=invalid'
            if not 1<=len(keys)<=50 or len(set(keys))!=len(keys):return invalid
            for key in keys:
                p=next((p for p in r['Window'] if p['Key']==key),None)
                if not p or p['Status'] not in ('Missing','Time needed'):return invalid
                tm=p['Time']
                if p['Status']=='Time needed':
                    try:tm=int(datetime.datetime.fromisoformat(v('time-'+key)).timestamp())
                    except Exception:return invalid
                if not now()-14*DAY<tm<=now() or tm in ticks:return invalid
                ticks.add(tm);selected.append(dict(p,Time=tm,Decision='Manual review',NeedsRemoteCheck=not app.local() and not demo_mode))
            selected.sort(key=lambda p:p['Time'])
            if demo_mode:
                for p in selected:counted(r,p,True)
                return base+'?notice=demo'
            r['Pending']=selected;save()
            try:app.submit(self.id,r)
            except Exception as x:r['Issue']='Reconnect Last.fm' if getattr(x,'kind','')=='last' else 'Sync failed. Needle will retry automatically.'
            save();return review if r['Issue'] else base+'?notice=added'
        return fail
def worker(stop):
    pool=concurrent.futures.ThreadPoolExecutor(max_workers=16)
    def do(id,lock):
        try:app.check(id,app.load(id))
        except Exception:pass
        finally:lock.release()
    while not stop.wait(1):
        with app.db() as c:ids=c.execute('SELECT id FROM listeners WHERE due>0 AND due<=? LIMIT 1000',(now(),)).fetchall()
        for (id,) in ids:
            lock=app.lock_for(id)
            if lock.acquire(False):pool.submit(do,id,lock)
    pool.shutdown(wait=False,cancel_futures=True)
if __name__=='__main__':
    try:
        e=settings()
        if e.get('TZ'):os.environ['TZ']=e['TZ'];time.tzset()
        app=App(e);host,port=e.get('LISTEN_ADDR','127.0.0.1:8787').rsplit(':',1)
        server=ThreadingHTTPServer((host.strip('[]'),int(port)),Handler)
    except Exception as x:print('Configuration or startup error: '+str(x),file=sys.stderr);sys.exit(1)
    stop=threading.Event()
    if app.configured:threading.Thread(target=worker,args=(stop,),daemon=True).start()
    def shutdown(*a):stop.set();threading.Thread(target=server.shutdown,daemon=True).start()
    signal.signal(signal.SIGTERM,shutdown);signal.signal(signal.SIGINT,shutdown)
    server.serve_forever();server.server_close()
