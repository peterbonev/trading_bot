#include "monitor.hpp"
#include <iostream>
using namespace dukafix;
using namespace dukafix::risk;
int checks=0;
void check(bool yes){require(yes,"assertion");++checks;}
I d(const char* x){return decimal(x);}
Policy fixture_policy(){
    Rule eur{d("1000"),d("1000"),d("5000"),d("0.00001"),d("0.0001")};
    Rule jpy{d("1000"),d("1000"),d("5000"),d("0.001"),d("0.01")};
    return {{{"EUR/USD",eur},{"GBP/USD",eur},{"USD/JPY",jpy}},2000,5000,100,d("2"),d("4"),d("5000"),d("20"),20,5,d("0.10")};
}
void book(View& v,std::string pair,const char* bid,const char* ask,I t=1000){
    v.instruments[pair]="1";v.books[pair]={Book{pair,"r1",{{d(bid),d("100000"),"12:00:00"}},{{d(ask),d("100000"),"12:00:00"}},1,"20261130-12:00:00"},t};
}
View fixture(){
    View v;v.feed={1,true,false,1};v.trade={1,true,false,1};v.account_seen=true;v.account_received_ms=1000;v.account_data={"USD",d("100"),d("80"),100};
    book(v,"EUR/USD","1.10000","1.10002");
    book(v,"GBP/USD","1.25000","1.25002");
    book(v,"USD/JPY","150.000","150.003");return v;
}
int main(){
    try{
        auto p=fixture_policy();auto v=fixture();Proposal buy{"EUR/USD","1",d("1000"),d("1.09900"),d("1.10200")};
        auto eval=[&](const View& w,const Policy& z,const Proposal& q,const std::map<std::string,Protection>& prot={},I now=1100,I unresolved=0){return evaluate(w,z,q,prot,now,unresolved);};
        auto r=eval(v,p,buy);check(r.math_pass&&!r.execution_enabled);check(r.planned_loss==d("1.22"));check(r.additional_margin==d("11.0007"));check(r.gross_usd==d("1100.07"));
        check(r.blockers.size()==3);
        auto sell=buy;sell.side="2";sell.stop=d("1.10100");sell.target=d("1.09800");
        check(eval(v,p,sell).math_pass);check(eval(v,p,sell).planned_loss==d("1.20"));
        auto j=Proposal{"USD/JPY","1",d("1000"),d("149.900"),d("150.200")};
        r=eval(v,p,j);check(r.math_pass);check(r.gross_usd==d("1000"));check(r.additional_margin==d("10"));check(r.planned_loss>d("0.85")&&r.planned_loss<d("0.86"));
        auto jshort=j;jshort.side="2";jshort.stop=d("150.100");jshort.target=d("149.800");check(eval(v,p,jshort).math_pass);
        auto q=buy;q.qty=d("500");check(!eval(v,p,q).math_pass);q.qty=d("1500");check(!eval(v,p,q).math_pass);
        q=buy;q.stop=d("1.10000");check(!eval(v,p,q).math_pass);q.stop=d("1.099001");check(!eval(v,p,q).math_pass);
        q=buy;q.target=d("1.10001");check(!eval(v,p,q).math_pass);
        q=buy;q.stop=d("1.095");check(!eval(v,p,q).math_pass);
        q=buy;q.pair="XAU/USD";check(!eval(v,p,q).math_pass);
        auto bad=v;bad.feed.online=false;check(!eval(bad,p,buy).math_pass);bad=v;bad.trade.hold=true;check(!eval(bad,p,buy).math_pass);
        bad=v;bad.account_data.currency="EUR";check(!eval(bad,p,buy).math_pass);
        bad=v;bad.account_received_ms=-1;check(!eval(bad,p,buy).math_pass);
        bad=v;bad.account_received_ms=10000;check(!eval(bad,p,buy).math_pass);
        check(!eval(v,p,buy,{},3001).math_pass);check(!eval(v,p,buy,{},999).math_pass);
        check(!eval(v,p,buy,{},1100,1).math_pass);
        bad=v;bad.account_data.margin=d("30");check(!eval(bad,p,buy).math_pass);
        bad=v;bad.account_data.leverage=10;check(!eval(bad,p,buy).math_pass);
        bad=v;bad.instruments["EUR/USD"]="2";check(!eval(bad,p,buy).math_pass);
        bad=v;book(bad,"EUR/USD","1.1","1.10030");check(!eval(bad,p,buy).math_pass);
        bad=v;book(bad,"EUR/USD","1.1","1.09999");check(!eval(bad,p,buy).math_pass);
        bad=v;bad.orders["x"]={{"x","ex","GBP/USD","2","I",d("1000"),d("500"),d("1.25")},"1","c","2",OrderState::Partial};check(!eval(bad,p,buy).math_pass);
        bad.orders["x"].state=OrderState::RetryUnknown;bad.orders["x"].evidence.leaves=0;check(!eval(bad,p,buy).math_pass);
        bad=v;bad.exposures["GBP/USD"]={"GBP/USD",-d("1000"),d("1.25")};
        check(!eval(bad,p,buy).math_pass);
        std::map<std::string,Protection> prot{{"GBP/USD",{1,-d("1000"),d("1.251")}}};
        r=eval(bad,p,buy,prot);check(r.math_pass);check(r.existing_loss==d("1.13"));check(r.total_loss==d("2.35"));check(r.gross_usd==d("2350.09"));
        prot["GBP/USD"].trade_generation=2;check(!eval(bad,p,buy,prot).math_pass);
        prot["GBP/USD"].trade_generation=1;prot["GBP/USD"].amount=-d("2000");check(!eval(bad,p,buy,prot).math_pass);
        prot["GBP/USD"].amount=-d("1000");prot["GBP/USD"].stop=d("1.25001");check(!eval(bad,p,buy,prot).math_pass);
        prot["GBP/USD"].stop=d("1.254");check(!eval(bad,p,buy,prot).math_pass);
        bad=v;bad.exposures["EUR/USD"]={"EUR/USD",d("1000"),d("1.1")};check(!eval(bad,p,buy).math_pass);
        auto low=p;low.max_gross_usd=d("1000");check(!eval(v,low,buy).math_pass);
        low=p;low.max_trade_loss=d("1");check(!eval(v,low,buy).math_pass);
        low=p;low.max_leverage=0;check(!eval(v,low,buy).math_pass);
        bad=v;bad.reconciled=true;bad.execution_enabled=true;check(!eval(bad,p,buy).execution_enabled);
        auto sized=size(v,p,buy,{},1100,0,d("5000"));
        check(sized.quantity==d("1000")&&sized.diagnostic.math_pass&&!sized.diagnostic.execution_enabled);
        auto more=p;more.max_trade_loss=d("5");more.max_total_loss=d("6");
        sized=size(v,more,buy,{},1100,0,d("5000"));
        check(sized.quantity==d("4000"));
        check(size(v,more,buy,{},1100,0,d("2500")).quantity==d("2000"));
        check(size(v,p,buy,{},1100,0,d("999")).quantity==0);
        check(size(v,p,buy,{},1100,1,d("5000")).quantity==0);
        low=p;low.max_trade_loss=d("1");
        check(size(v,low,buy,{},1100,0,d("5000")).quantity==0);
        low=more;low.rules["EUR/USD"].step=d("100");
        auto grid=size(v,low,buy,{},1100,0,d("5000"));
        check(grid.quantity==d("4300"));
        auto next=buy;next.qty=grid.quantity+d("100");check(!eval(v,low,next).math_pass);
        // Verify conservative rounding and overflow refusal.
        check(mul(1,1)==1);check(ceildiv(3,2)==2);
        try{mul(std::numeric_limits<I>::max(),std::numeric_limits<I>::max());throw std::logic_error("overflow missed");}
        catch(const std::runtime_error&){++checks;}
        auto mv=v;mv.exposures["EUR/USD"]={"EUR/USD",d("1000"),d("1.1")};
        ExitPlan exit{1,d("1000"),d("1.099"),d("1.102")};
        auto mon=[&](const View& w,const ExitPlan& plan,I at=1100){return monitor(w,"EUR/USD",plan,at,2000);};
        check(mon(mv,exit).alert==Alert::Monitor);
        book(mv,"EUR/USD","1.09890","1.09892");check(mon(mv,exit).alert==Alert::StopBreached);
        check(!mon(mv,exit).execution_enabled);
        book(mv,"EUR/USD","1.10200","1.10202");check(mon(mv,exit).alert==Alert::TargetReached);
        check(mon(mv,exit,3001).alert==Alert::HoldUnknown);
        mv.exposures["EUR/USD"].amount=-d("1000");exit.amount=-d("1000");exit.stop=d("1.101");exit.target=d("1.098");
        book(mv,"EUR/USD","1.10098","1.10100");check(mon(mv,exit).alert==Alert::StopBreached);
        book(mv,"EUR/USD","1.09798","1.09800");check(mon(mv,exit).alert==Alert::TargetReached);
        mv.exposures["EUR/USD"].amount=-d("2000");check(mon(mv,exit).alert==Alert::HoldUnknown);
        mv.exposures["EUR/USD"].amount=0;check(mon(mv,exit).alert==Alert::FlatObserved);
        mv.exposures.clear();check(mon(mv,exit).alert==Alert::HoldUnknown);
        mv.trade.generation=2;check(mon(mv,exit).alert==Alert::HoldUnknown);
        mv=v;mv.exposures["EUR/USD"]={"EUR/USD",-d("1000"),d("1.1")};
        mv.feed.online=false;check(mon(mv,exit).alert==Alert::HoldUnknown);
        // Actual state reducer receives account observation and invalidates receipt on disconnect.
        State state("TEST");auto g=state.connect(Channel::Trade);
        auto m=message("U2");set(m.getHeader(),34,"1");set(m,7004,"TEST");set(m,15,"USD");set(m,7005,"100");set(m,7006,"80");set(m,7007,"100");
        check(state.ingest(Channel::Trade,g,m,1234)==Outcome::Accepted);check(state.view().account_received_ms==1234);
        state.disconnect(Channel::Trade,g);check(state.view().account_received_ms==-1);
        std::cout<<"FIX_PORTFOLIO_RISK_PASS "<<checks<<"\n";
        std::cout<<"FIXTURE_EURUSD_LONG_LOSS_USD 1.22\nFIXTURE_EURUSD_MARGIN_USD 11.0007\nEXECUTION_ENABLED false\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<"FIX_RISK_HOLD "<<e.what()<<" at check "<<checks<<"\n";return 2;}
}
