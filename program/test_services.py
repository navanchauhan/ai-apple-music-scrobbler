import unittest, tempfile, json, os, urllib.parse, hashlib, base64
from pathlib import Path
from unittest.mock import patch
from model import *
from services import *
HERE=Path(__file__).resolve().parent
class Providers(unittest.TestCase):
    def test_fake_requests_and_storage(self):
        fixture=json.loads((HERE/'fixtures/provider-messages.json').read_text())
        fake_key=ec.generate_private_key(ec.SECP256R1()).private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()).decode()
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            env=dict(DATA_DIR=folder,SECRET=base64.b64encode(os.urandom(32)).decode(),APPLE_PRIVATE_KEY=fake_key,APPLE_TEAM_ID='TEAM',APPLE_KEY_ID='KEY',LASTFM_KEY='KEY',LASTFM_SECRET='SECRET')
            app=App(env)
            r=record(dict(Apple=seal(app.key,'invented-apple','test/apple'),Last=seal(app.key,'invented-last','test/last'),Username='paper_listener'))
            app.save('test',r);self.assertEqual(app.cred('test',app.load('test'),'Last'),'invented-last')
            with self.assertRaises(Exception):app.cred('other',r,'Last')
            def request(url,fields=None,headers=None,**kw):
                if url.startswith('https://api.music.apple.com/'):
                    self.assertEqual(headers['Music-User-Token'],'invented-apple')
                    self.assertIn('Bearer ',headers['Authorization'])
                    self.assertEqual(len(unb(headers['Authorization'].split('.')[-1])),64)
                    response=dict(fixture['apple_history']['reply']);response.pop('next');return 200,response,{}
                self.assertEqual(url,'https://ws.audioscrobbler.com/2.0/')
                expected=hashlib.md5((''.join(k+str(fields[k]) for k in sorted(fields) if k not in ('format','api_sig'))+'SECRET').encode()).hexdigest()
                self.assertEqual(fields['api_sig'],expected)
                if fields['method']=='auth.getSession':return 200,fixture['lastfm_get_session_reply'],{}
                if fields['method']=='user.getRecentTracks':
                    self.assertEqual(fields['sk'],'invented-last');return 403,{'error':33},{}
                raise AssertionError(fields['method'])
            with patch.object(app,'request',side_effect=request):
                tracks=app.apple('invented-apple')
                self.assertEqual(tracks[0]['Seconds'],201)
                self.assertIn('100x100',tracks[0]['Art'])
                self.assertEqual(app.last('auth.getSession',{'token':'xyz'})['session']['name'],'paper_listener')
                self.assertEqual(app.history('test',r,now()-3600),[]);self.assertTrue(app.local())
    def test_rate_limit_shared_block_and_recovery(self):
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            app=App(dict(DATA_DIR=folder,APPLE_REQUESTS_PER_SECOND='5',LASTFM_HISTORY_MODE='local'))
            t=now();clock=[0.0];requests=[]
            def request(url,**kwargs):
                requests.append(clock[0])
                return (429,{}, {'Retry-After':'30'}) if len(requests)<=2 else (200,{'data':[]},{})
            def sleep(seconds):clock[0]+=seconds
            with patch('services.time.monotonic',side_effect=lambda:clock[0]),patch('services.time.time',side_effect=lambda:t+clock[0]),patch('services.time.sleep',side_effect=sleep),patch.object(app,'jwt',return_value='fake-token'),patch.object(app,'request',side_effect=request):
                r=record(dict(Apple=seal(app.key,'fake-apple','one/apple'),Last=seal(app.key,'fake-last','one/last'),Activity=now(),Head=[],Checked=now()-10))
                app.check('one',r)
                self.assertIn('rate limiting',r['Issue'])
                self.assertEqual(interval(r,now()),30)
                with app.db() as c:self.assertEqual(c.execute('SELECT due FROM listeners WHERE id=?',('one',)).fetchone()[0],now()+30)
                self.assertEqual(app.apple_delay,.4)
                clock[0]=15
                with self.assertRaises(Error) as err:app.apple('another-listener')
                self.assertEqual(err.exception.kind,'rate')
                self.assertEqual(requests,[0])
                clock[0]=30;app.check('one',r)
                self.assertEqual(app.backoff,60)
                self.assertEqual(app.apple_delay,.8)
                clock[0]=60;app.check('one',r)
                self.assertEqual(requests,[0,30])
                clock[0]=90;app.check('one',r)
                self.assertEqual(r['Issue'],'')
                self.assertEqual(interval(r,now()),10)
                self.assertEqual(app.apple_delay,.8)
                with app.db() as c:self.assertEqual(c.execute('SELECT due FROM listeners WHERE id=?',('one',)).fetchone()[0],now()+10)
                clock[0]=150;app.check('one',r)
                self.assertEqual(app.apple_delay,.4)
                self.assertEqual(app.backoff,30)
                clock[0]=210;app.check('one',r)
                self.assertEqual(app.apple_delay,.2)
                self.assertEqual(app.backoff,0)
    def test_rate_limit_recovery_without_intervening_requests_and_cap(self):
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            app=App(dict(DATA_DIR=folder,APPLE_REQUESTS_PER_SECOND='5'))
            clock=[0.];limit=[True]
            def request(*args,**kwargs):
                return (429,{}, {}) if limit[0] else (200,{'data':[]},{})
            def sleep(seconds):clock[0]+=seconds
            with patch('services.time.monotonic',side_effect=lambda:clock[0]),patch('services.time.sleep',side_effect=sleep),patch.object(app,'jwt',return_value='fake'),patch.object(app,'request',side_effect=request):
                with self.assertRaises(Error):app.apple('fake')
                self.assertEqual(app.backoff,30)
                limit[0]=False;clock[0]=90;app.apple('fake')
                self.assertEqual(app.backoff,0)
                self.assertEqual(app.apple_delay,.2)
                limit[0]=True;clock[0]=91
                for wait,spacing in [(30,.4),(60,.8),(120,1.6),(240,3.2),(480,3.2),(960,3.2),(960,3.2)]:
                    with self.assertRaises(Error):app.apple('fake')
                    self.assertEqual(app.backoff,wait)
                    self.assertEqual(app.apple_delay,spacing)
                    clock[0]=app.block
    def test_pacing_uses_deadlines_and_discards_missed_slots(self):
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            app=App(dict(DATA_DIR=folder,APPLE_REQUESTS_PER_SECOND='5'))
            clock=[0.];lateness=[.12];requests=[]
            def sleep(seconds):clock[0]+=seconds+lateness[0]
            def request(*args,**kwargs):
                requests.append((clock[0],kwargs['headers']['Music-User-Token']))
                return 200,{'data':[]},{}
            with patch('services.time.monotonic',side_effect=lambda:clock[0]),patch('services.time.sleep',side_effect=sleep),patch.object(app,'jwt',return_value='fake'),patch.object(app,'request',side_effect=request):
                for i in range(5):app.apple('synthetic-'+str(i%2))
                for actual,expected in zip([t for t,_ in requests],[0,.32,.52,.72,.92]):
                    self.assertAlmostEqual(actual,expected)
                self.assertEqual([token for _,token in requests],['synthetic-0','synthetic-1','synthetic-0','synthetic-1','synthetic-0'])
                # A suspension across several slots must not create a backlog.
                lateness[0]=1.
                app.apple('synthetic-0')
                missed=clock[0]
                lateness[0]=0.
                app.apple('synthetic-1')
                self.assertAlmostEqual(clock[0]-missed,.2)
                clock[0]+=3
                app.apple('synthetic-0')
                idle=clock[0]
                app.apple('synthetic-1')
                self.assertAlmostEqual(clock[0]-idle,.2)

    def test_history_rollover_uses_one_snapshot_for_all_pages_and_matching(self):
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            app=App(dict(DATA_DIR=folder,LASTFM_HISTORY_MODE='required'))
            t=1800000000;clock=[t];calls=[]
            p=play(dict(Title='Invented boundary',Artist='Synthetic ensemble',Seconds=180,Time=t-14*DAY+1,Decision='Estimated play'))
            r=record(dict(Username='synthetic',Last=seal(app.key,'invented','listener/last'),Window=[dict(p)],Pending=[dict(p)]))
            def last(method,fields,*args):
                self.assertEqual(method,'user.getRecentTracks')
                calls.append(dict(fields))
                clock[0]+=1 # Wall clock crosses the boundary between pages.
                track=[dict(name=p['Title'],artist={'#text':p['Artist']},date={'uts':str(p['Time'])})] if fields['page']==2 else []
                return dict(recenttracks={'@attr':{'totalPages':'2'},'track':track})
            with patch('services.now',side_effect=lambda:clock[0]),patch.object(app,'last',side_effect=last):
                app.compare_stored('listener',r,t)
                self.assertEqual(r['Window'][0]['Status'],'Already counted')
                self.assertEqual([(q['from'],q['to'],q['page']) for q in calls],[(t-14*DAY,t,1),(t-14*DAY,t,2)])
                clock[0]=t;calls.clear();r['Ledger']=[];r['Window']=[dict(p)]
                app.submit('listener',r)
                self.assertFalse(r['Pending'])
                self.assertTrue(r['Window'][0]['Done'])
                self.assertEqual(r['Total'],0)
                self.assertEqual([(q['from'],q['to'],q['page']) for q in calls],[(t-14*DAY,t,1),(t-14*DAY,t,2)])

if __name__=='__main__':unittest.main()
