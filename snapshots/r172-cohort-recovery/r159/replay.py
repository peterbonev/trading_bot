"""Offline paired-quote account simulation. Inputs are precomputed shadow plans, not broker authority."""
from dataclasses import dataclass
from r155.handoff import integer, require, digest
from r156.bridge import evaluate

S=100000000
TICK=1000
SLIP=5000  # 0.5 pip on USD-quoted FX, per side; R145 fixture
FEE=S//10  # round-trip fixture fee
INITIAL=100*S
SYMBOLS={'EUR/USD','GBP/USD'}

@dataclass(frozen=True)
class Quote:
    at:int
    symbol:str
    bid:int
    ask:int
    def validate(self):
        integer(self.at);require(self.symbol in SYMBOLS,'SYMBOL')
        integer(self.bid,SLIP+1);integer(self.ask,self.bid)
        require(self.bid%TICK==self.ask%TICK==0,'PRICE_GRID')

@dataclass
class Position:
    symbol:str
    side:int
    quantity:int
    entry:int
    stop:int
    target:int
    opened:int
    deadline:int
    margin:int
    sleeve:str
    lower:int
    upper:int


def pnl(p,price):
    # Signed integer division floors negative P/L and rounds positive down.
    return p.side*p.quantity*(price-p.entry)//S-FEE


def exit_price(p,q):
    return q.bid-SLIP if p.side==1 else q.ask+SLIP


def replay(events,*,binary,cap=5000*S,initial=INITIAL,leverage=100,trail=None):
    """Strictly ordered quote events with zero or one precomputed causal plan each.

    Plan schema: R146 shadow plan plus symbol, decision_available_ms, lower/upper
    (frozen prior H1 band prices at signal). Evidence source is caller supplied;
    this engine does not certify plan causality or compute forecasts/indicators.
    One position across portfolio, no forced final close or missing-quote fill.
    """
    integer(cap,1);integer(initial,1);integer(leverage,1,100)
    cash=initial;peak=initial;max_dd=0;last=-1;position=None;trades=[];vetoes=[];marks=[];last_mark=None;count=0;trail_updates=0
    for q,plan in events:
        q.validate();require(q.at>last,'QUOTE_ORDER');last=q.at;count+=1
        closed=False
        if position is not None and q.symbol==position.symbol:
            p=position;mark=exit_price(p,q);raw=q.bid if p.side==1 else q.ask
            why=None
            if p.side*(raw-p.stop)<=0:why='STOP'
            elif q.at>=p.deadline:why='TIME'
            elif raw<=p.lower or raw>=p.upper:why='BAND'
            elif p.side*(raw-p.target)>=0:why='TARGET'
            if why:
                # No favorable gap improvement at target. Stops use observed adverse price.
                if why=='TARGET':mark=min(mark,p.target-SLIP) if p.side==1 else max(mark,p.target+SLIP)
                require(mark>0,'EXIT_PRICE');net=pnl(p,mark);cash+=net
                trades.append(dict(symbol=p.symbol,sleeve=p.sleeve,opened=p.opened,closed=q.at,quantity=p.quantity,
                    entry=p.entry,exit=mark,reason=why,net_pnl=net,fee=FEE,margin=p.margin))
                position=None;last_mark=None;closed=True
            else:
                last_mark=mark
                if trail is not None:
                    stop=trail(p,q)
                    if stop is not None:
                        integer(stop,1)
                        require(p.sleeve.endswith('_B') and stop%TICK==0 and p.side*(stop-p.stop)>0
                                and p.side*(raw-stop)>0 and p.side*(p.target-stop)>0,'TRAIL_CONTRACT')
                        p.stop=stop;trail_updates+=1
        if plan is not None:
            why=None
            if position is not None or closed:why='PORTFOLIO_OCCUPIED_OR_SAME_EVENT_EXIT'
            elif cash<=0:why='EQUITY_DEPLETED'
            else:
                try:
                    require(plan['symbol']==q.symbol and plan['execution_enabled'] is False,'PLAN_BOUNDARY')
                    signal=integer(plan['signal_ms']);available=integer(plan['decision_available_ms']);qt=integer(plan['quote_ms'])
                    require(signal<=available<q.at and qt==q.at and q.at-signal<=60000,'PLAN_CLOCK')
                    require(plan['sleeve'] in ('LONG_A','LONG_B','SHORT_A','SHORT_B'),'SLEEVE')
                    side=1 if plan['sleeve'].startswith('LONG') else -1
                    lo=integer(plan['lower'],1);hi=integer(plan['upper'],lo+1)
                    require(lo<q.bid<=q.ask<hi,'BAND_ENTRY')
                    horizon=integer(plan['horizon_minutes'],1,120)
                    # Projection ONLY: synthetic simulated account, not observed broker inventory.
                    s=dict(kind='R152_OBSERVED_SNAPSHOT1',execution_enabled=False,inventory_complete=False,instrument_status_verified=False,
                        feed_epoch=1,trade_epoch=2,feed_sequence=2,trade_sequence=1,observed_ms=q.at,captured_ms=q.at,
                        books={q.symbol:dict(epoch=1,sequence=2,at=q.at,bid=q.bid,ask=q.ask,receipt=q.at)},
                        instrument_status={q.symbol:dict(epoch=1,sequence=1,status='1',receipt=q.at)},
                        account=dict(currency='USD',equity=cash,margin=cash,leverage=leverage,receipt=q.at),
                        exposures={q.symbol:dict(amount=0,price=0,receipt=q.at)},orders={})
                    d=dict(execution_enabled=False,symbol=q.symbol,epoch=1,sequence=2,quote_ms=q.at,bid=q.bid,ask=q.ask,
                        receipt_ms=q.at,decision_ms=q.at,signal_ms=signal,reason='SHADOW_PLAN',plan=plan)
                    r=evaluate(s,d,binary=binary,now=q.at,cap=cap,unresolved=0)
                    if not r['math_pass']:
                        why=r['reason']
                        require(why not in ('NATIVE_DIAGNOSTIC_HOLD',),'ENGINE_FAILURE')
                    else:
                        entry=q.ask+SLIP if side==1 else q.bid-SLIP
                        position=Position(q.symbol,side,r['quantity'],entry,plan['stop'],plan['target'],q.at,q.at+horizon*60000,r['additional_margin'],plan['sleeve'],lo,hi)
                        last_mark=exit_price(position,q)
                except (KeyError,TypeError,AttributeError,ValueError) as e:
                    # Infrastructure failure must not silently become an ordinary trading veto.
                    if str(e)=='ENGINE_FAILURE':raise
                    why=str(e) if isinstance(e,ValueError) else 'MALFORMED_PLAN'
            if why:vetoes.append(dict(at=q.at,symbol=q.symbol,reason=why))
        equity=cash+(pnl(position,last_mark) if position else 0)
        used=position.margin if position else 0
        peak=max(peak,equity);max_dd=max(max_dd,peak-equity)
        marks.append(dict(at=q.at,cash=cash,equity=equity,used_margin=used,usable_margin=equity-used,
                          mark_stale=position is not None and q.symbol!=position.symbol))
    # No claim of full mark-to-market during gaps. Missing terminal exit means unscoreable.
    return dict(kind='R159_OFFLINE_SIMULATION1',data_qualified=False,forecast_qualified=False,execution_enabled=False,
        trail_updates=trail_updates,initial=initial,realized_cash=cash,realized_pnl=cash-initial,unresolved=position is not None,
        scoreable_fixture=bool(count) and position is None,quote_events=count,trades=trades,vetoes=vetoes,
        max_observed_drawdown=max_dd,marks=marks,final_observed_equity=marks[-1]['equity'] if marks else initial,
        admission='HOLD')
