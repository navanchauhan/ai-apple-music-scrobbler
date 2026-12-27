import unittest, tempfile
from pathlib import Path
from unittest.mock import patch
from model import record,play
from pages import render,demo
from services import App,serialization,ec
class Pages(unittest.TestCase):
    def test_rail_interval_and_journal_order(self):
        class Local:
            applekey=True
            def local(self):return False
        current=1800000000
        r=record(dict(Apple='fake',Last='fake',Username='paper_listener',Activity=current-86401,
                     Recent=[play(dict(Title='Earlier imported',Time=current-500)),play(dict(Title='Newest accepted',Time=current-200))]))
        with patch('pages.now',return_value=current):
            b=render(Local(),r,'/',{},signed=True)
            for issue in ('Sync failed. Needle will retry automatically.','Apple Music is rate limiting requests. Needle will retry automatically.'):
                r.update(Issue=issue,Pending=[play({})])
                self.assertIn('Checks about every 60 minutes',render(Local(),r,'/',{},signed=True))
            r.update(Issue='',Pending=[],Window=[play(dict(Title='Held',Artist='Synthetic',Seconds=180,Time=current-60,First=current-60,Decision='Likely skip'))])
            self.assertIn('>1 held for review</a>.</p>',render(Local(),r,'/',{},signed=True))
        self.assertIn('@paper_listener',b)
        self.assertIn('Checks about every 60 minutes',b)
        self.assertLess(b.index('Newest accepted'),b.index('Earlier imported'))
    def test_invalid_signing_curve(self):
        key=ec.generate_private_key(ec.SECP384R1()).private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()).decode()
        with tempfile.TemporaryDirectory() as d:
            app=App(dict(DATA_DIR=d,APPLE_PRIVATE_KEY=key))
            self.assertIsNone(app.applekey)
            b=render(app,record(), '/', {'view':'connections'},signed=True)
            self.assertIn('Check the Apple Music signing key.',b)
            self.assertIn('Unavailable',b)
            self.assertNotIn('musickit/v3/musickit.js',b)
