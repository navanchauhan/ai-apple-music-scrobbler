import os,subprocess,tempfile,unittest,time,http.client,socket
from pathlib import Path
from urllib.parse import urlencode
HERE=Path(__file__).resolve().parent
class HTTP(unittest.TestCase):
    def test_demo_entrypoint(self):
        with tempfile.TemporaryDirectory(dir=HERE) as tmp:
            sock=socket.socket();sock.bind(('127.0.0.1',0));port=sock.getsockname()[1];sock.close()
            env={k:v for k,v in os.environ.items() if k not in ('SECRET','WORKOS_CLIENT_ID','WORKOS_API_KEY','APPLE_TEAM_ID','APPLE_KEY_ID','APPLE_PRIVATE_KEY','LASTFM_KEY','LASTFM_SECRET')}
            origin=f'http://127.0.0.1:{port}'
            env.update(APP_URL=origin,LISTEN_ADDR=f'127.0.0.1:{port}',DATA_DIR=tmp)
            proc=subprocess.Popen([str(HERE/'run')],cwd=tmp,env=env)
            def request(method,path,data=None,headers={}):
                c=http.client.HTTPConnection('127.0.0.1',port,timeout=2);c.request(method,path,data,headers);r=c.getresponse();s=r.status;h=dict(r.getheaders());b=r.read().decode();c.close();return s,h,b
            try:
                for _ in range(50):
                    try:s,h,b=request('GET','/');break
                    except OSError:time.sleep(.05)
                self.assertEqual(s,200);self.assertIn('A journal for Apple Music',b);self.assertEqual(h['Cache-Control'],'no-store')
                self.assertEqual(request('GET','/api/playing')[0],401)
                self.assertEqual(request('GET','/api/login')[1]['Location'],'/?setup=1')
                self.assertIn('12,408 scrobbles sent',request('GET','/demo')[2])
                self.assertEqual(request('POST','/action?demo=1','op=pause')[0],403)
                s,h,b=request('POST','/action?demo=1','op=pause',{'Origin':origin,'Content-Type':'application/x-www-form-urlencoded'});self.assertEqual(s,303)
                cookie=h['Set-Cookie'].split(';')[0];self.assertLess(len(cookie),4096)
                self.assertIn('Resume syncing',request('GET','/demo',headers={'Cookie':cookie})[2]);self.assertIn('Pause syncing',request('GET','/demo')[2])
                self.assertEqual(request('GET','/missing')[0],404)
            finally:
                proc.terminate();self.assertEqual(proc.wait(10),0)
if __name__=='__main__':unittest.main()
