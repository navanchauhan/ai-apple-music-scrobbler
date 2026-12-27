import json,unittest,base64
from pathlib import Path
from model import *
from services import unseal
ROOT=Path(__file__).resolve().parent
class Test(unittest.TestCase):
    def test_initial_activity_and_chronological_recent(self):
        t=1800000000
        r=record()
        watch(r,[],t)
        self.assertEqual(interval(r,t),10)
        self.assertEqual(r['Head'],[])
        r['Activity']=t-90000;r['Head']=None
        watch(r,[dict(ID='fresh')],t)
        self.assertEqual(interval(r,t),10)
        r['Activity']=t-90000
        watch(r,[dict(ID='different')],t)
        self.assertEqual(interval(r,t),10)
        r['Recent']=[play(dict(Time=t-60,Title='Newest')),play(dict(Time=t-120,Title='Old'))]
        counted(r,play(dict(Time=t-3600,Title='From review')),True)
        self.assertEqual([p['Title'] for p in r['Recent']],['Newest','Old','From review'])
    def test_seal(self):
        x=json.loads((ROOT/'fixtures/sealed.json').read_text())
        for v in x['values']:self.assertEqual(unseal(base64.b64decode(x['SECRET']),v['stored'],v['additional_data']),v['plain'])
    def test_examples(self):
        x=json.loads((ROOT/'fixtures/examples.json').read_text());t=1800000000
        def track(s):
            q=x['tracks'][s];return dict(ID=s,Title=q['title'],Artist=q['artist'],Seconds=q['seconds'])
        def convert(s):
            return play(track(s['track'])|dict(Time=t-s['started_ago'] if 'started_ago' in s else 0,Decision=s.get('label',''),Done=s.get('counted',False),First=t-s['first_seen_ago'] if 'first_seen_ago' in s else 0,Before=t-s['seen_before_ago'] if 'seen_before_ago' in s else 0))
        for c in x['cases']:
            with self.subTest(case=c['name']):
                old=[convert(s) for s in c['stored']];r=record(dict(Window=old,Head=[p['ID'] for p in old],LastPoll=t-c['last_check_ago']))
                watch(r,[track(s) for s in c['apple']],t);match(r['Window'],[convert(s) for s in c['lastfm']],[convert(s) for s in c['ledger']],t)
                got=[dict(track=p['ID'],status=p['Status'],label=p['Decision'],started_ago=t-p['Time'] if p['Time'] else None) for p in r['Window']]
                self.assertEqual(got,c['expect']);self.assertEqual(sum(bool(held(p,t)) for p in r['Window']),c['held']);self.assertEqual([p['ID'] for p in r['Pending']],c.get('queued',[]))
if __name__=='__main__':unittest.main()
