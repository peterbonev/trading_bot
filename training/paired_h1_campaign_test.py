"""Synthetic acquisition-control tests, not market-data evidence."""
import datetime as dt
import hashlib
import lzma
import struct
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import paired_h1 as h1
from calendar_corpus import Calendar
from paired_h1_tick_campaign import run

START=28401120 # divisible by 60; historical UTC minute
END=START+101*60
CAL=Calendar(1,START,END,((START,END),))
RAW=lzma.compress(b''.join(struct.pack('>IIIff',i*60000,100002,100000,1.,1.)
                         for i in range(60)))
PIN=hashlib.sha256(RAW).hexdigest()

def store(*a,**kw):return {'sha256':PIN}

class Tests(unittest.TestCase):
    def campaign(self,fetch):
        with patch('paired_h1_tick_campaign.time.sleep'):
            return run('unused','EURUSD',CAL,START,END,100000,60000,101,1,
                       acquire_fn=fetch,store_fn=store)

    def test_101_paired_hours(self):
        r=self.campaign(lambda *a,**k:('https://example.invalid',RAW))
        self.assertEqual((r['paired_h1'],r['attempted'],r['status']),
                         (101,101,'H1_STRUCTURAL_PASS'))
        self.assertFalse(r['economic_qualified'])

    def test_100_hours_hold_and_all_attempted(self):
        attempts=[]
        def fetch(*a,**k):
            attempts.append(1)
            if len(attempts)==1:raise HTTPError('https://example.invalid',404,'missing',None,None)
            return 'https://example.invalid',RAW
        r=self.campaign(fetch)
        self.assertEqual((r['paired_h1'],r['attempted'],r['status']),(100,101,'HOLD'))

    def test_denial_stops_and_accounts_for_every_hour(self):
        def fetch(*a,**k):raise HTTPError('https://example.invalid',429,'limit',None,None)
        r=self.campaign(fetch)
        self.assertEqual((r['paired_h1'],r['attempted'],len(r['rows']),r['status']),
                         (0,1,101,'HOLD'))
        self.assertTrue(all(x['status']=='NOT_ATTEMPTED' for x in r['rows'][1:]))

    def test_monthly_bid_failure_still_requests_ask(self):
        calls=[]
        def fetch(url):
            calls.append(url)
            if 'BID_' in url:raise OSError('unavailable')
            return RAW
        with patch.object(h1,'get',side_effect=fetch),patch.object(h1,'store',side_effect=store):
            with self.assertRaisesRegex(ValueError,'failures.*bid.*success.*ask'):
                h1.fetch_duka('unused','EURUSD',2024,1,100000)
        self.assertEqual(len(calls),2)
        self.assertIn('ASK_',calls[1])

if __name__=='__main__':unittest.main()
