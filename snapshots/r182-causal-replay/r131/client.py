"""Python integration for local JForex gateway. No automatic retry of mutations."""
import socket
from pathlib import Path

class GatewayHold(RuntimeError):
    pass

class Client:
    def __init__(self,path):
        self.path=str(Path(path))
    def request(self,*fields,timeout=100):
        if not fields or any(not isinstance(f,str) or any(c in f for c in '\t\r\n\x00') for f in fields):
            raise ValueError('invalid request')
        request=('\t'.join(fields)+'\n').encode()
        if len(request)>4096:raise ValueError('request too large')
        try:
            with socket.socket(socket.AF_UNIX,socket.SOCK_STREAM) as s:
                s.settimeout(timeout);s.connect(self.path);s.sendall(request)
                parts=[];total=0
                while True:
                    data=s.recv(65536)
                    if not data:break
                    total+=len(data)
                    if total>16*1024*1024:raise GatewayHold('response limit')
                    parts.append(data)
        except OSError as e:
            raise GatewayHold('request outcome unknown; do not retry mutations; reconcile command ID') from e
        response=b''.join(parts).decode('utf-8')
        if not response.endswith('\n'):raise GatewayHold('incomplete response; do not retry mutations')
        if response.startswith('HOLD\t'):raise GatewayHold(response.strip())
        return response.rstrip('\n')
    def account(self):return self.request('ACCOUNT')
    def positions(self):return self.request('POSITIONS')
    def command(self,id):return self.request('COMMAND',id)
    def history(self,symbol,start_ms,end_ms,dataset):
        return self.request('HISTORY',symbol,str(start_ms),str(end_ms),dataset)
    def submit(self,id,label,symbol,kind,amount_millions,price,slippage_pips,stop,target):
        return self.request('SUBMIT',id,label,symbol,kind,*map(str,(amount_millions,price,slippage_pips,stop,target)),timeout=25)
    def close(self,id,order_id,partial_millions=None):
        return self.request('CLOSE',id,order_id,'FULL' if partial_millions is None else str(partial_millions),timeout=25)

    def amend(self,id,order_id,field,price):
        if field not in ('SL','TP'):raise ValueError('protective field required')
        return self.request('AMEND',id,order_id,field,str(price),timeout=25)

    def unresolved(self):return self.request('UNRESOLVED')
    def order_history(self,symbol,start_ms,end_ms):return self.request('ORDER_HISTORY',symbol,str(start_ms),str(end_ms))

    def quote(self,symbol):return self.request("QUOTE",symbol,timeout=25)
