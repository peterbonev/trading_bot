"""Private disk-backed validated parent snapshot; bounded scan and segment access."""
import hashlib
import json
import struct
import tempfile
from contextlib import ExitStack
from binance_funding_v2 import QUOTE, decimal, need, uint

OFFSET = struct.Struct('<Q')
MAX_LINE = 16384


class ParentIndex:
    def __init__(self, parent, sidecar, expected_count, parent_sha, sidecar_sha):
        need(uint(expected_count), 'parent count')
        self._stack = ExitStack()
        try:
            self._rows = self._stack.enter_context(tempfile.TemporaryFile())
            self._offsets = self._stack.enter_context(tempfile.TemporaryFile())
            with open(parent, 'rb') as p, open(sidecar, 'rb') as e:
                h, g = hashlib.sha256(), hashlib.sha256()
                magic = p.read(8); h.update(magic)
                need(magic == b'TBQSEQ01', 'parent magic')
                last = update = 0
                for i in range(1, expected_count+1):
                    raw = p.read(QUOTE.size); line = e.readline(MAX_LINE+1)
                    need(len(raw)==QUOTE.size and 0<len(line)<=MAX_LINE and line.endswith(b'\n'), 'record bounds')
                    s,t,b,a = QUOTE.unpack(raw)
                    x = json.loads(line); bp,ap,bq,aq = [decimal(x[k],True) for k in ('bid','ask','bid_qty','ask_qty')]
                    u,tx = x['update_id'],x['transaction_ms']
                    need(s==i==x['sequence'] and uint(t) and t==x['event_ms'] and t>=last and uint(u) and u>update and
                         uint(tx) and tx<=t and bp<=ap and b==float(bp) and a==float(ap) and (bp==ap or b<a), 'parent evidence')
                    last,update=t,u; h.update(raw); g.update(line)
                    self._offsets.write(OFFSET.pack(self._rows.tell()))
                    self._rows.write(raw); self._rows.write(line)
                need(not p.read(1) and not e.read(1), 'parent trailing data')
                need(h.hexdigest()==parent_sha and g.hexdigest()==sidecar_sha, 'parent pins')
            self.count=expected_count; self.parent_sha=parent_sha; self.sidecar_sha=sidecar_sha
        except BaseException:
            self._stack.close(); raise
    def __enter__(self):return self
    def __exit__(self,*args):self._stack.close()
    def segment_rows(self, segment, offset, max_rows):
        """Verify rebased segment and yield exact prices/size. Single-owner only."""
        need(segment[:8]==b'TBQSEQ01' and (len(segment)-8)%QUOTE.size==0, 'segment layout')
        n=(len(segment)-8)//QUOTE.size
        need(type(offset) is int and 0<=offset and uint(max_rows) and 0<n<=max_rows and offset+n<=self.count, 'segment budget')
        self._offsets.seek(offset*OFFSET.size)
        self._rows.seek(OFFSET.unpack(self._offsets.read(OFFSET.size))[0])
        for j in range(1,n+1):
            s,t,b,a=QUOTE.unpack(self._rows.read(QUOTE.size));x=json.loads(self._rows.readline(MAX_LINE+1))
            need(s==offset+j and segment[8+(j-1)*QUOTE.size:8+j*QUOTE.size]==QUOTE.pack(j,t,b,a),'segment parent mismatch')
            yield j,t,b,a,tuple(decimal(x[k],True) for k in ('bid','ask','bid_qty','ask_qty'))
