import copy,unittest
from fractions import Fraction as F
from review_evidence_store import pin
from multifill_execution_attribution import _attribute

P=dict(scope_sha256='1'*64,account_pin='2'*64,capture_epoch='epoch')

def fixture(side='LONG',partial=False):
    rows=[];evidence=[];other='SHORT' if side=='LONG' else 'LONG'
    # Open 2 @ 100, close 1 @ 110, add 3 @ 120, close 2 @ 130, close 2 @ 90.
    data=[('OPEN',side,'2','100'),('CLOSE',other,'1','110'),('OPEN',side,'3','120'),('CLOSE',other,'2','130'),('CLOSE',other,'2','90')]
    for i,(kind,sd,qty,px) in enumerate(data[:4] if partial else data,1):
        rows.append(dict(event=dict(kind='INTENT',order_id=i,symbol='EURUSD',side=sd),allocations=[]))
        e=dict(kind='FILL',order_id=i,seq=i*3,fill_id=i,quantity=qty,price=px)
        a=[dict(position_id=5,fill_id=i,kind=kind,quantity=qty)]
        z=dict(ordinal=i*10,native_order=str(i),native_fill=str(i))
        ev=dict(P,schema='TBFILLIDENTITYREVIEW02',event_sequence=e['seq'],event_sha256=pin(e),allocations_sha256=pin(a),capture_ordinal=z['ordinal'],native_order=z['native_order'],native_fill=z['native_fill'],executed_ms=i*100)
        z['evidence_sha256']=pin(ev);rows.append(dict(event=e,allocations=a,source=z));evidence.append(ev)
    return rows,evidence,dict(positions={5:('EURUSD',side,F(2),F(230))} if partial else {})

class Tests(unittest.TestCase):
    def run_attr(self,side='LONG',partial=False):
        r,e,s=fixture(side,partial);return _attribute(r,P,s,5,e)
    def test_interleaved_long(self):
        x=self.run_attr();self.assertEqual(x['status'],'CLOSED');self.assertEqual(x['realized_gross'],'-10');self.assertEqual(x['opened_quantity'],'5');self.assertEqual(x['closed_quantity'],'5');self.assertEqual(x['weighted_open_price'],'112');self.assertEqual(x['weighted_close_price'],'110')
    def test_mirrored_short(self):self.assertEqual(self.run_attr('SHORT')['realized_gross'],'10')
    def test_partial(self):
        x=self.run_attr(partial=True);self.assertEqual(x['status'],'PARTIAL');self.assertEqual(x['remaining_basis'],'230');self.assertEqual(x['realized_gross'],'40')
    def test_wrong_inventory(self):
        r,e,s=fixture(partial=True);s['positions'][5]=('EURUSD','LONG',F(2),F(231))
        with self.assertRaises(ValueError):_attribute(r,P,s,5,e)
    def test_repin_wrong_fill(self):
        r,e,s=fixture();e[1]['native_fill']='wrong';r[3]['source']['evidence_sha256']=pin(e[1])
        with self.assertRaises(ValueError):_attribute(r,P,s,5,e)
    def test_incomplete_evidence(self):
        r,e,s=fixture()
        with self.assertRaises(ValueError):_attribute(r,P,s,5,e[:-1])
    def test_time_reversal(self):
        r,e,s=fixture();e[1]['executed_ms']=1;r[3]['source']['evidence_sha256']=pin(e[1])
        with self.assertRaises(ValueError):_attribute(r,P,s,5,e)
    def test_shared_fill_allocation(self):
        r,e,s=fixture();r[1]['event']['quantity']='3';r[1]['allocations'].append(dict(position_id=9,fill_id=1,kind='OPEN',quantity='1'))
        e[0]['event_sha256']=pin(r[1]['event']);e[0]['allocations_sha256']=pin(r[1]['allocations']);r[1]['source']['evidence_sha256']=pin(e[0])
        self.assertEqual(_attribute(r,P,s,5,e)['realized_gross'],'-10')
    def test_no_net_or_order_authority(self):
        x=self.run_attr();self.assertFalse(any(x[k] for k in ('net_qualified','source_authenticated','execution_qualified','training_qualified','order_authorized','production_qualified')))
if __name__=='__main__':unittest.main()
