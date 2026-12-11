"""Read-only broker metadata adapter. No transport, order admission or credentials."""
from dataclasses import dataclass, replace
from fractions import Fraction
import hashlib
import json
import re
from r164.sizing import Rules
from r161.hedge import Policy, S, ceiling

SYMBOLS={'EUR/USD','GBP/USD'}
MAX_AGE=300000


def require(ok,why):
    if not ok:raise ValueError(why)


def integer(v,lo=0,hi=2**63-1):
    require(type(v) is int and lo<=v<=hi,'INTEGER')
    return v


def decimal(v):
    require(isinstance(v,str) and re.fullmatch(r'(?:0|[1-9][0-9]{0,15})(?:\.[0-9]{1,8})?',v),'DECIMAL')
    return Fraction(v)


def units(v):
    n=decimal(v);require(n.denominator==1 and 0<=n<=2**63-1,'INTEGER_UNITS');return int(n)


def money(v):
    n=decimal(v)*S;require(n.denominator==1 and n<=2**63-1,'MONEY');return int(n)


def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class CommissionRules(Rules):
    commission_amount:int=0
    commission_units:int=1
    def __post_init__(self):
        super().__post_init__()
        integer(self.commission_amount);integer(self.commission_units,1)
    def fee(self,qty):
        return max(self.fee_floor,ceiling(abs(qty)*self.commission_amount,self.commission_units)) if qty else 0


def envelope(record,*,expected_broker,expected_environment,expected_account,expected_symbol,expected_epoch,expected_sha256,now):
    """The expected digest must come from the trusted capture/review caller.
    Hash pinning is integrity checking, NOT proof of broker authentication.
    """
    require(type(record) is dict and record.get('kind')=='R165_METADATA1','ENVELOPE')
    require(expected_broker in ('OANDA_V20','CTRADER') and expected_environment in ('DEMO','LIVE') and expected_symbol in SYMBOLS,'SCOPE')
    require(isinstance(expected_account,str) and 0<len(expected_account)<=128,'ACCOUNT')
    require((record['broker'],record['environment'],record['account'],record['symbol'],integer(record['epoch'],1))==(expected_broker,expected_environment,expected_account,expected_symbol,integer(expected_epoch,1)),'IDENTITY')
    require(isinstance(expected_sha256,str) and re.fullmatch(r'[0-9a-f]{64}',expected_sha256) and digest(record)==expected_sha256,'DIGEST')
    age=integer(now)-integer(record['receipt_ms']);require(0<=age<=MAX_AGE,'STALE_METADATA')
    return record['payload']


def inspect(record,**expected):
    out=dict(kind='R165_METADATA_REVIEW1',admission='HOLD',execution_enabled=False,account_authenticated=False,grid_ready=False,simulation_profile_ready=False)
    try:
        raw=envelope(record,**expected);symbol=expected['expected_symbol'];account=expected['expected_account']
        if expected['expected_broker']=='CTRADER':
            # Full symbol response and light symbol mapping must be captured together.
            require(str(integer(raw['ctidTraderAccountId'],1))==account,'ACCOUNT_RESPONSE')
            light=raw['light'];full=raw['full'];sid=integer(light['symbolId'],1)
            require(integer(full['symbolId'],1)==sid and light['symbolName']==symbol.replace('/',''),'SYMBOL_RESPONSE')
            require(integer(full['digits'])==5 and integer(full['pipPosition'])==4,'PRICE_GRID')
            require(full['enableShortSelling'] is True,'SHORT_UNQUALIFIED')
            vals=[integer(full[k],1) for k in ('minVolume','stepVolume','maxVolume')]
            require(all(v%100==0 for v in vals),'FRACTIONAL_UNITS_UNSUPPORTED')
            minimum,step,maximum=(v//100 for v in vals)
            require(step<=minimum<=maximum and minimum%step==0,'GRID')
            return dict(out,grid_ready=True,minimum=minimum,step=step,max_order=maximum,
                        source_sha256=expected['expected_sha256'],reason='CTRADER_FEES_MARGIN_UNQUALIFIED')
        a=raw['account'];items=raw['instruments']
        require(a['id']==account and a['currency']=='USD' and a['hedgingEnabled'] is False,'ACCOUNT_RESPONSE')
        require(type(items) is list and len(items)==1,'INSTRUMENT_RESPONSE');i=items[0]
        require(i['name']==symbol.replace('/','_') and i['type']=='CURRENCY','SYMBOL_RESPONSE')
        require(integer(i['tradeUnitsPrecision'])==0 and integer(i['displayPrecision'])==5 and type(i['pipLocation']) is int and i['pipLocation']==-4,'PRICE_OR_UNIT_GRID')
        minimum=units(i['minimumTradeSize']);maximum_order=units(i['maximumOrderUnits']);maximum_position=units(i['maximumPositionSize'])
        require(0<minimum<=maximum_order and maximum_position>=minimum,'GRID_OR_UNKNOWN_POSITION_CAP')
        require(i['guaranteedStopLossOrderMode']=='DISABLED','GSL_UNSUPPORTED')
        c=i['commission'];amount=money(c['commission']);floor=money(c['minimumCommission']);basis=units(c['unitsTraded']);require(basis>0,'COMMISSION_BASIS')
        rate=decimal(i['marginRate']);require(0<rate<=1,'MARGIN_RATE')
        if 'marginRate' in a:
            override=decimal(a['marginRate']);require(0<override<=1,'ACCOUNT_MARGIN_RATE');rate=max(rate,override)
        # Conservative whole-number leverage, capped at 30; not exact broker margin computation.
        leverage=min(30,rate.denominator//rate.numerator)
        cap=min(5000,maximum_order,maximum_position);require(minimum<=cap and floor<=S,'SIMULATION_LIMIT')
        rules=CommissionRules(minimum,1,floor,amount,basis)
        return dict(out,grid_ready=True,simulation_profile_ready=True,minimum=minimum,step=1,max_order=maximum_order,max_position=maximum_position,
                    cap=cap,leverage=leverage,commission_amount=amount,commission_units=basis,fee_floor=floor,
                    source_sha256=expected['expected_sha256'],reason='OFFLINE_METADATA_ONLY')
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError,ZeroDivisionError):
        return dict(out,reason='UNQUALIFIED_METADATA')


def profile(record,**expected):
    result=inspect(record,**expected)
    require(result['simulation_profile_ready'],'METADATA_HOLD')
    # Fixed initial $100 and $2 budget remain simulation policy, not account balance.
    return (CommissionRules(result['minimum'],result['step'],result['fee_floor'],result['commission_amount'],result['commission_units']),
            replace(Policy(),leverage=result['leverage']),result['cap'])
