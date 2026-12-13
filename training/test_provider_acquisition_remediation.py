import unittest
from unittest.mock import Mock
from provider_acquisition_remediation import queue, batch


def planner(p, s, **params):
    return f'{p}/{s}/{params["hour"]}'


def inventory(provider='dukascopy', states=('PRESENT','MISSING','MISSING')):
    rows = []
    for i, state in enumerate(states):
        params = dict(start='2025-01-01', end='2025-01-01', kind='tick',
                      interval='M1', hour=i, week=1)
        rows.append(dict(parameters=params, request=planner(provider,'EURUSD',**params),
                         status=state))
    return dict(schema='TBARCHIVEINVENTORY01', provider=provider, symbol='EURUSD',
                source_authenticated=False, training_qualified=False, rows=rows,
                expected=len(rows), errors=[])


class Remediation(unittest.TestCase):
    def call(self, inv, **kwargs):
        q = queue(inv, planner)
        a = Mock(side_effect=lambda p,s,**params: (planner(p,s,**params),b'raw'))
        st = Mock(return_value={'execution_qualified':False})
        sleep = Mock()
        opts = dict(limit=50, delay=2, execute=True)
        opts.update(kwargs)
        r = batch(q, '.', acquire=a, store=st, sleep=sleep, **opts)
        return r,a,st,sleep

    def test_only_missing(self):
        r,a,st,sleep = self.call(inventory())
        self.assertEqual(a.call_count,2)
        self.assertEqual(st.call_count,2)
        sleep.assert_called_once_with(2)
        self.assertFalse(r['training_qualified'])
        self.assertEqual(r['status'],'READINESS_RECHECK_REQUIRED')

    def test_dry(self):
        r,a,st,_ = self.call(inventory(),execute=False)
        self.assertEqual(len(r['selected']),2)
        a.assert_not_called();st.assert_not_called()

    def test_limit(self):
        r,a,_,_ = self.call(inventory(),limit=1)
        self.assertEqual(len(r['selected']),1)
        self.assertEqual(a.call_count,1)
        for n in (0,51,True):
            with self.assertRaises(ValueError):self.call(inventory(),limit=n)
        with self.assertRaises(ValueError):self.call(inventory(),delay=1)

    def test_hold(self):
        for state in ('CONFLICT','IMPORT_REVIEW_HOLD'):
            r,a,_,_ = self.call(inventory(states=(state,'MISSING')))
            self.assertEqual(r['queue_status'],'MANUAL_HOLD');a.assert_not_called()
        inv=inventory();inv['errors']=['bad receipt']
        r,a,_,_=self.call(inv);a.assert_not_called()
        self.assertEqual(r['queue_status'],'MANUAL_HOLD')

    def test_fxcm_never_fetches(self):
        r,a,_,_=self.call(inventory('fxcm'))
        a.assert_not_called()
        self.assertEqual(r['queue_status'],'AUTHORIZED_IMPORT_ONLY')

    def test_tampering(self):
        inv=inventory();inv['rows'][0]['request']='bad'
        with self.assertRaises(ValueError):queue(inv,planner)
        inv=inventory();inv['rows'][1]=inv['rows'][0]
        with self.assertRaises(ValueError):queue(inv,planner)

    def test_stop_on_first_failure(self):
        a=Mock(side_effect=OSError('offline'));st=Mock()
        r=batch(queue(inventory(),planner),'.',acquire=a,store=st,limit=3,
                delay=2,execute=True,sleep=Mock())
        self.assertEqual(a.call_count,1);st.assert_not_called()
        self.assertEqual(r['results'][0]['status'],'ERROR_HOLD')

    def test_mismatch_never_stored(self):
        a=Mock(return_value=('wrong',b'raw'));st=Mock()
        r=batch(queue(inventory(),planner),'.',acquire=a,store=st,limit=3,
                delay=2,execute=True,sleep=Mock())
        st.assert_not_called();self.assertEqual(a.call_count,1)
        self.assertEqual(r['results'][0]['status'],'ERROR_HOLD')


if __name__=='__main__':unittest.main()
