"""Synthetic signed-in action regressions with a loopback HTTP server and no upstream network."""
import http.client
import json
import tempfile
import threading
import unittest
import urllib.parse
import zlib
from pathlib import Path
from unittest.mock import patch
import needle

HERE=Path(__file__).resolve().parent

class JournalActions(unittest.TestCase):
    def test_sync_lost_reply_then_remote_recovery_and_paused_reconnect(self):
        with tempfile.TemporaryDirectory(dir=HERE) as folder:
            server=needle.ThreadingHTTPServer(('127.0.0.1',0),needle.Handler)
            origin='http://127.0.0.1:'+str(server.server_port)
            app=needle.App(dict(DATA_DIR=folder,APP_URL=origin,LASTFM_HISTORY_MODE='required'))
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            listener='synthetic-listener'
            t=needle.now()
            track=needle.play(dict(ID='sample',Title='Paper Moonrise',Artist='Imaginary Echoes',Seconds=180,Time=t-300,Decision='Estimated play'))
            credentials=dict(Apple=needle.seal(app.key,'fake-apple',listener+'/apple'),Last=needle.seal(app.key,'fake-last',listener+'/last'))
            r=needle.record(dict(**credentials,Username='test_listener',Checked=t-31,Head=[],Window=[dict(track)],Pending=[dict(track)]))
            app.save(listener,r)
            cookie='session='+needle.seal(app.key,needle.b64(zlib.compress(json.dumps(dict(data=dict(id=listener,sid='synthetic-session'),expires=t+3600)).encode())),'cookie/session')
            remote=[]
            sent=[]
            apples=[]
            def apple(token,*args):
                apples.append(token)
                return []
            def last(method,params,*args):
                self.assertEqual(params['sk'],'fake-last')
                if method=='user.getRecentTracks':
                    return dict(recenttracks={'@attr':{'totalPages':'1'},'track':remote[:]})
                self.assertEqual(method,'track.scrobble')
                self.assertTrue(app.load(listener)['Pending'][0]['Attempted'])
                sent.append(dict(params))
                remote.append(dict(name=params['track[0]'],artist={'#text':params['artist[0]']},date={'uts':str(params['timestamp[0]'])}))
                raise needle.Error() # Remote accepted; transport lost reply.
            def action(op,**kwargs):
                client=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=5)
                try:
                    client.request('POST','/action',urllib.parse.urlencode(dict(op=op,**kwargs),doseq=True),{'Origin':origin,'Cookie':cookie,'Content-Type':'application/x-www-form-urlencoded'})
                    resp=client.getresponse();resp.read()
                    self.assertEqual(resp.status,303)
                    return resp.getheader('Location')
                finally:client.close()
            with patch.object(needle,'app',app,create=True),patch.object(app,'apple',side_effect=apple),patch.object(app,'last',side_effect=last):
                thread.start()
                try:
                    self.assertEqual(action('sync'),'/')
                    r=app.load(listener)
                    self.assertEqual(r['Issue'],'Sync failed. Needle will retry automatically.')
                    self.assertTrue(r['Pending'][0]['Attempted'])
                    self.assertEqual(len(sent),1)
                    self.assertEqual(action('sync'),'/?notice=busy')
                    r['Checked']=needle.now()-31;app.save(listener,r)
                    self.assertEqual(action('sync'),'/')
                    r=app.load(listener)
                    self.assertEqual(len(sent),1)
                    self.assertFalse(r['Pending'])
                    self.assertEqual(r['Issue'],'')
                    self.assertTrue(r['Window'][0]['Done'])
                    self.assertEqual(r['Ledger'][0]['Key'],track['Key'])
                    self.assertEqual(r['Total'],0)
                    self.assertEqual(action('pause'),'/')
                    r=app.load(listener)
                    self.assertTrue(r['Paused'])
                    self.assertIsNone(r['Head'])
                    count=len(apples)
                    paused_window=r['Window']
                    def test_token(token,*args):
                        apples.append(token)
                        return [dict(ID='ignored-baseline',Title='Not a play while paused',Artist='Synthetic Quartet',Seconds=200)]
                    with patch.object(app,'apple',side_effect=test_token):
                        self.assertEqual(action('apple',token='renewed-fake-token'),'/')
                    r=app.load(listener)
                    self.assertEqual(r['Window'],paused_window)
                    self.assertTrue(r['Paused'])
                    self.assertIsNone(r['Head'])
                    self.assertEqual(r['LastPoll'],0)
                    self.assertEqual(app.cred(listener,r,'Apple'),'renewed-fake-token')
                    self.assertEqual(apples[count:],['renewed-fake-token'])
                    with app.db() as c:self.assertEqual(c.execute('SELECT due FROM listeners WHERE id=?',(listener,)).fetchone()[0],0)
                    self.assertEqual(len(sent),1)
                    self.assertEqual(action('resume'),'/')
                    r=app.load(listener)
                    self.assertFalse(r['Paused'])
                    self.assertEqual(r['Head'],[])
                    self.assertEqual(apples[-1],'renewed-fake-token')
                    self.assertEqual(len(sent),1)
                    with patch.object(app,'apple',side_effect=needle.Error('rate')) as unavailable:
                        self.assertEqual(action('scan'),'/?notice=failed')
                        self.assertEqual(app.load(listener)['Issue'],'')
                        r=app.load(listener);r['Checked']=needle.now()-31;app.save(listener,r)
                        self.assertEqual(action('sync'),'/')
                        self.assertIn('rate limiting',app.load(listener)['Issue'])
                        self.assertEqual(action('pause'),'/')
                        self.assertEqual(action('resume'),'/')
                        self.assertIn('rate limiting',app.load(listener)['Issue'])
                        unavailable.reset_mock()
                        # Add selected uses only stored Apple list and fresh Last.fm history.
                        p=needle.play(dict(Title='Invented Missing',Artist='Synthetic Trio',Seconds=180,Time=t-90,Decision='Likely skip',Status='Missing'))
                        r=app.load(listener);r['Window']=[p];app.save(listener,r)
                        def accept(method,params,*args):
                            if method=='user.getRecentTracks':
                                return dict(recenttracks={'@attr':{'totalPages':'1'},'track':[]})
                            self.assertEqual(method,'track.scrobble')
                            self.assertEqual(params['track[0]'],p['Title'])
                            return {'scrobbles':{'scrobble':{'ignoredMessage':{'code':'0'}}}}
                        with patch.object(app,'last',side_effect=accept) as history:
                            self.assertEqual(action('import',play=p['Key']),'/?notice=added')
                            self.assertEqual([call.args[0] for call in history.call_args_list],['user.getRecentTracks','user.getRecentTracks','track.scrobble'])
                        unavailable.assert_not_called()
                        self.assertEqual(app.load(listener)['Total'],1)
                    with patch.object(app,'apple',side_effect=needle.Error('apple')):
                        self.assertEqual(action('scan'),'/?notice=failed')
                        self.assertEqual(app.load(listener)['Issue'],'Reconnect Apple Music')
                finally:
                    server.shutdown();thread.join();server.server_close()

if __name__=='__main__':unittest.main()
