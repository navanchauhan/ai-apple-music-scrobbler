import os,base64,json,sqlite3,threading,urllib.request,urllib.parse,urllib.error,hashlib,ssl,time
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import serialization,hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from model import *
def settings():
    e={}
    try:
        for line in open('.env'):
            if '=' in line and not line.lstrip().startswith('#'):
                k,v=line.strip().split('=',1);e[k.strip()]=v.strip().strip('"\'')
    except FileNotFoundError:pass
    return e|dict(os.environ)
def b64(b):return base64.urlsafe_b64encode(b).decode().rstrip('=')
def unb(s):return base64.urlsafe_b64decode(s+'='*(-len(s)%4))
def seal(key,s,aad):
    n=os.urandom(12);return b64(n+AESGCM(key).encrypt(n,s.encode(),aad.encode()))
def unseal(key,s,aad):
    b=unb(s);return AESGCM(key).decrypt(b[:12],b[12:],aad.encode()).decode()
class Error(Exception):
    def __init__(self,kind='failed',code=0,status=0):self.kind=kind;self.code=code;self.status=status
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
class App:
    def __init__(self,e):
        self.e=e;self.url=e.get('APP_URL','http://localhost:8787').rstrip('/')
        try:
            self.key=base64.b64decode(e['SECRET'],validate=True) if e.get('SECRET') else os.urandom(32)
            assert len(self.key)==32
        except Exception:raise ValueError('SECRET')
        try:
            self.pace=int(e.get('APPLE_REQUESTS_PER_SECOND','5'));assert 1<=self.pace<=1000
        except Exception:raise ValueError('APPLE_REQUESTS_PER_SECOND')
        self.mode=e.get('LASTFM_HISTORY_MODE','auto')
        if self.mode not in ('auto','local','required'):raise ValueError('LASTFM_HISTORY_MODE')
        self.configured=all(e.get(k) for k in ('SECRET','WORKOS_CLIENT_ID','WORKOS_API_KEY','APPLE_TEAM_ID','APPLE_KEY_ID','APPLE_PRIVATE_KEY','LASTFM_KEY','LASTFM_SECRET'))
        self.applekey=None
        try:self.applekey=serialization.load_pem_private_key(e.get('APPLE_PRIVATE_KEY','').replace('\\n','\n').encode(),None)
        except Exception:pass
        if not isinstance(self.applekey,ec.EllipticCurvePrivateKey) or not isinstance(self.applekey.curve,ec.SECP256R1):self.applekey=None
        folder=e.get('DATA_DIR','data');os.makedirs(folder,mode=0o700,exist_ok=True)
        self.path=os.path.join(folder,'needle.sqlite');self.db_lock=threading.Lock();self.lock=threading.Lock();self.locks={};self.pace_lock=threading.Lock();self.next_apple=0;self.block=0;self.backoff=0;self.apple_delay=1/self.pace;self.apple_recover_at=None;self.local_until=0;self.live={}
        with self.db() as c:
            c.execute('PRAGMA journal_mode=WAL');c.execute('CREATE TABLE IF NOT EXISTS listeners(id TEXT PRIMARY KEY,due INTEGER NOT NULL,payload BLOB NOT NULL)');c.execute('CREATE INDEX IF NOT EXISTS next_check ON listeners(due)')
        self.opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    def db(self):return sqlite3.connect(self.path,timeout=5)
    def lock_for(self,id):
        with self.lock:return self.locks.setdefault(id,threading.Lock())
    def load(self,id):
        with self.db() as c:row=c.execute('SELECT payload FROM listeners WHERE id=?',(id,)).fetchone()
        return record(json.loads(row[0]) if row else None)
    def save(self,id,r):
        r['Ledger']=[q for q in r['Ledger'] if q.get('Time',0)>now()-14*DAY]
        due=0 if not connected(r) or offline(r) or r['Paused'] else (r['Checked']+interval(r,now()) if r['Checked'] else now())
        with self.db() as c:c.execute('INSERT OR REPLACE INTO listeners VALUES(?,?,?)',(id,due,json.dumps(r,ensure_ascii=False).encode()))
    def delete(self,id):
        with self.db() as c:c.execute('DELETE FROM listeners WHERE id=?',(id,))
    def cred(self,id,r,k):return unseal(self.key,r[k],id+'/'+k.lower())
    def request(self,url,fields=None,headers=None,jsonbody=False,timeout=12):
        data=None
        if fields is not None:
            data=(json.dumps(fields) if jsonbody else urllib.parse.urlencode(fields)).encode()
            headers=(headers or {})|{'Content-Type':'application/json' if jsonbody else 'application/x-www-form-urlencoded'}
        try:
            with self.opener.open(urllib.request.Request(url,data=data,headers=headers or {}),timeout=timeout) as f:return f.status,json.loads(f.read()),f.headers
        except urllib.error.HTTPError as e:
            try:b=json.loads(e.read())
            except Exception:b={}
            return e.code,b,e.headers
        except Exception:raise Error()
    def jwt(self,browser=False):
        t=now();claims={'iss':self.e['APPLE_TEAM_ID'],'iat':t,'exp':t+3600}
        if browser:claims['origin']=[self.url]
        s=b64(json.dumps({'alg':'ES256','kid':self.e['APPLE_KEY_ID']},separators=(',',':')).encode())+'.'+b64(json.dumps(claims,separators=(',',':')).encode())
        a,b=decode_dss_signature(self.applekey.sign(s.encode(),ec.ECDSA(hashes.SHA256())))
        return s+'.'+b64(a.to_bytes(32,'big')+b.to_bytes(32,'big'))
    def apple(self,token,head=None,full=True):
        result=[];off=None;seen=set()
        for i in range(10):
            with self.pace_lock:
                t=time.monotonic()
                if t<self.block:raise Error('rate')
                # One shared monotonic deadline sequence. Wake-up lateness must not
                # accumulate as a new delay on every request; missed slots are discarded.
                deadline=max(t,self.next_apple)
                while t<deadline:
                    time.sleep(deadline-t)
                    t=time.monotonic()
                self.next_apple=deadline+self.apple_delay
                if t>=self.next_apple:self.next_apple=t+self.apple_delay
            url='https://api.music.apple.com/v1/me/recent/played/tracks?types=songs&limit=30'+('&offset='+off if off else '')
            status,b,h=self.request(url,headers={'Authorization':'Bearer '+self.jwt(),'Music-User-Token':token})
            if status==429:
                with self.pace_lock:
                    from email.utils import parsedate_to_datetime
                    try:retry=int(h.get('Retry-After',0))
                    except Exception:
                        try:retry=parsedate_to_datetime(h['Retry-After']).timestamp()-time.time()
                        except Exception:retry=0
                    self.backoff=min(960,max(30,self.backoff*2));self.block=max(self.block,time.monotonic()+max(retry,self.backoff))
                    self.apple_delay=min(16/self.pace,self.apple_delay*2);self.apple_recover_at=self.block+60
                raise Error('rate')
            if status in (401,403):raise Error('apple')
            if status!=200 or not isinstance(b,dict) or not isinstance(b.get('data'),list) or any(not isinstance(p,dict) or not p.get('id') for p in b['data']):
                raise Error()
            with self.pace_lock:
                t=time.monotonic()
                if self.backoff and t>=self.apple_recover_at:
                    self.apple_delay=max(1/self.pace,self.apple_delay/2)
                    self.backoff=self.backoff//2 if self.backoff>30 else 0
                    self.apple_recover_at=t+60 if self.backoff else None
            for p in b['data']:
                a=p.get('attributes') or {};art=(a.get('artwork') or {}).get('url','').replace('{w}','100').replace('{h}','100');u=urllib.parse.urlsplit(art)
                result.append(dict(ID=p['id'],Title=a.get('name',''),Artist=a.get('artistName',''),Album=a.get('albumName',''),Seconds=int(a.get('durationInMillis') or 0)//1000,Art=art if u.scheme=='https' and (u.hostname or '').endswith('.mzstatic.com') else ''))
            if not full and head and overlap([p['ID'] for p in result],head) is not None:break
            if not b['data'] or not b.get('next'):break
            off=urllib.parse.parse_qs(urllib.parse.urlsplit(b['next']).query).get('offset',[''])[0]
            if not off or not off.isdecimal() or off in seen:break
            seen.add(off)
        return result[:300]
    def last(self,method,fields,timeout=12):
        f={'method':method,'api_key':self.e['LASTFM_KEY']}|{k:str(v) for k,v in fields.items()}
        f['api_sig']=hashlib.md5((''.join(k+f[k] for k in sorted(f))+self.e['LASTFM_SECRET']).encode()).hexdigest();f['format']='json'
        status,b,_=self.request('https://ws.audioscrobbler.com/2.0/',f,timeout=timeout)
        code=int(b.get('error',0))
        if code or status!=200:raise Error('last' if code==9 else 'failed',code,status)
        return b
    def local(self):return self.mode=='local' or self.mode=='auto' and now()<self.local_until
    def history(self,id,r,start,end=None):
        if end is None:end=now()
        if self.local():return []
        result=[]
        try:
            for i in range(1,21):
                b=self.last('user.getRecentTracks',dict(user=r['Username'],sk=self.cred(id,r,'Last'),limit=200,**{'from':start,'to':end,'page':i}))['recenttracks'];pages=int(b['@attr']['totalPages'])
                if not isinstance(b['track'],list) or pages>20:raise Error()
                for q in b['track']:
                    if q.get('@attr',{}).get('nowplaying')=='true':continue
                    p=dict(Title=q['name'],Artist=q['artist']['#text'],Time=int(q['date']['uts']))
                    if not p['Title'] or not p['Artist']:raise Error()
                    result.append(p)
                if i>=pages:return result
        except Error as x:
            if self.mode=='auto' and x.code==33 and x.status in (200,403):self.local_until=now()+3600;return []
            raise
        except Exception:raise Error()
        raise Error()
    def submit(self,id,r):
        if not r['Pending']:return
        t=now()
        history=self.history(id,r,max(t-14*DAY,min(p['Time'] for p in r['Pending'])-1800),t)
        match(r['Pending'],history,r['Ledger'],t)
        keep=[]
        for p in r['Pending']:
            s=p['Status']
            if s=='Already counted':counted(r,p)
            elif s!='Missing':
                if s=='Possible match':r['Issue']='Possible duplicate held for review.';p['Decision']='Possible match'
            elif self.local() and (p.get('Attempted') or p.get('NeedsRemoteCheck')):
                p['Decision']='Delivery uncertain';r['Issue']='A previous submission could not be verified. Check Last.fm before adding it from Review history.' if p.get('Attempted') else 'History access changed. Check Last.fm and select missing plays again.'
            else:keep.append(p);continue
            for q in r['Window']:
                if q.get('Key')==p.get('Key'):q.update(p)
        r['Pending']=keep
        while r['Pending']:
            batch=r['Pending'][:50];fields={'sk':self.cred(id,r,'Last')}
            for i,p in enumerate(batch):
                p['Attempted']=True
                for k,v in [('artist',p['Artist']),('track',p['Title']),('duration',p['Seconds']),('timestamp',p['Time']),('album',p.get('Album'))]:
                    if v or k!='album':fields[f'{k}[{i}]']=v
            self.save(id,r)
            try:
                b=self.last('track.scrobble',fields)['scrobbles']['scrobble'];b=b if isinstance(b,list) else [b]
                if len(b)!=len(batch):raise Error()
                codes=[int(x['ignoredMessage']['code']) for x in b]
            except Error as x:
                if x.code:
                    for p in batch:p['Attempted']=False
                raise
            for p,c in zip(batch,codes):
                if c==0:counted(r,p,True)
                else:r['Issue']='Last.fm ignored some tracks.'
            r['Pending']=r['Pending'][len(batch):];self.save(id,r)
    def compare_stored(self,id,r,t):
        h=self.history(id,r,t-14*DAY,t)
        r['LocalScan']=self.local();match(r['Window'],h,r['Ledger'],t)
        for p in r['Window']:
            if p['Status']=='Already counted':counted(r,p)
    def check(self,id,r,compare=False):
        if not connected(r) or r['Paused'] or offline(r):return
        try:
            token=self.cred(id,r,'Apple');self.cred(id,r,'Last')
        except Exception:return
        try:
            r['Issue']='';prev=r['LastPoll'];t=now()
            try:tracks=self.apple(token,r['Head'],compare)
            except Exception as x:
                if not compare:raise
                if getattr(x,'kind','')=='apple':r['Issue']='Reconnect Apple Music'
                self.save(id,r)
                return False
            watch(r,tracks,t)
            if compare:self.compare_stored(id,r,t)
            self.save(id,r)
            if not compare:self.submit(id,r)
            p=r['Window'][0] if r['Window'] else {}
            if not compare and r['PublishNowPlaying'] and p.get('First')==t and p.get('Batch')==1 and p.get('Decision')=='Observing' and t-prev<=30 and now()-t<=10:
                try:
                    f=dict(sk=self.cred(id,r,'Last'),artist=p['Artist'],track=p['Title'],duration=p['Seconds'])
                    if p['Album']:f['album']=p['Album']
                    self.last('track.updateNowPlaying',f,3);self.live[id]=(now()+20,p)
                except Exception:pass
        except Exception as x:
            r['Issue']={'apple':'Reconnect Apple Music','last':'Reconnect Last.fm','rate':'Apple Music is rate limiting requests. Needle will retry automatically.'}.get(getattr(x,'kind',''),'Sync failed. Needle will retry automatically.')
            r['Checked']=now()
            self.save(id,r)
            return False
        self.save(id,r)
        return True
