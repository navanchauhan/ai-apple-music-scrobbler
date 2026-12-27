import unittest, tempfile, json, os, urllib.parse, hashlib, base64
from pathlib import Path
from unittest.mock import patch
from model import *
from services import *
HERE=Path(__file__).resolve().parent
class Providers(unittest.TestCase):
    def test_fake_requests_and_storage(self):
        fixture=json.loads((HERE.parent/'.spec/fixtures/provider-messages.json').read_text())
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
if __name__=='__main__':unittest.main()
