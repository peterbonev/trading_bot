#define main r145_fixture_test_main
#include "../r145/test_risk.cpp"
#undef main
#include "adapter.hpp"
using namespace dukafix::bridge;
FIX::Message wire(FIX::Message m,const FIX::DataDictionary& dd){
    auto& h=m.getHeader();set(h,49,"MOCK");set(h,56,"TEST");set(h,34,"1");set(h,52,"20261130-12:00:00.000");
    FIX::Message p(m.toString(),dd,true);dd.validate(p);return p;
}
int main(int argc,char** argv){
    try{
        require(argc==2,"dictionary");FIX::DataDictionary dd(argv[1]);
        auto v=fixture();auto p=fixture_policy();
        Signal s{"shadow1","EUR/USD","LONG_B",1000000,1060000,1000,1,d("1.1"),d("1.10002"),d("1.099"),d("1.102"),d("5000"),1,1,10000,true,true};
        auto run=[&](const Signal& x,const View& w,const Policy& z,I un=0){return prepare(w,z,x,{},1100,un,"20261130-12:00:00.000");};
        auto r=run(s,v,p);check(r.draft_present&&r.quantity==d("1000")&&!r.execution_enabled);
        auto m=wire(r.draft,dd);check(type(m)=="D"&&get(m,54)=="1"&&get(m,38)=="1000"&&!has(m,44));
        auto bad=s;bad.factor_bp=5000;check(!run(bad,v,p).draft_present);
        auto wide=p;wide.max_trade_loss=d("5");wide.max_total_loss=d("6");
        r=run(s,v,wide);check(r.quantity==d("4000"));
        r=run(bad,v,wide);check(r.quantity==d("2000")&&!r.execution_enabled);
        bad.factor_bp=0;check(!run(bad,v,p).draft_present);bad.factor_bp=10001;check(!run(bad,v,p).draft_present);
        bad=s;bad.deterministic=false;check(!run(bad,v,p).draft_present);bad=s;bad.blockers_clear=false;check(!run(bad,v,p).draft_present);
        bad=s;bad.quote_ms=s.signal_ms-1;check(!run(bad,v,p).draft_present);
        bad=s;bad.quote_ms++;check(!run(bad,v,p).draft_present);
        bad=s;bad.feed_generation=2;check(!run(bad,v,p).draft_present);
        bad=s;bad.trade_generation=2;check(!run(bad,v,p).draft_present);
        bad=s;bad.sequence=2;check(!run(bad,v,p).draft_present);
        bad=s;bad.received_ms=999;check(!run(bad,v,p).draft_present);
        bad=s;bad.ask++;check(!run(bad,v,p).draft_present);
        bad=s;bad.sleeve="INVALID";check(!run(bad,v,p).draft_present);
        bad=s;bad.cap=d("999");check(!run(bad,v,p).draft_present);
        check(!run(s,v,p,1).draft_present);
        auto stale=v;stale.books["EUR/USD"].received_ms=0;auto shortage=p;shortage.quote_age_ms=1000;check(!run(s,stale,shortage).draft_present);
        auto changed=v;changed.books["EUR/USD"].book.sequence=2;check(!run(s,changed,p).draft_present);
        auto low=p;low.slippage_pips_10=3;check(!run(s,v,low).draft_present);
        auto sell=s;sell.sleeve="SHORT_A";sell.stop=d("1.101");sell.target=d("1.098");
        r=run(sell,v,p);check(r.draft_present&&get(wire(r.draft,dd),54)=="2");
        // Even forged upstream readiness cannot turn this into an execution API.
        auto forged=v;forged.reconciled=true;forged.execution_enabled=true;
        check(!run(s,forged,p).execution_enabled);
        // Exit monitor independent of model veto and entry limits.
        auto exitv=v;exitv.exposures["EUR/USD"]={"EUR/USD",d("1000"),d("1.1")};
        book(exitv,"EUR/USD","1.0989","1.09892");
        check(monitor(exitv,"EUR/USD",{1,d("1000"),d("1.099"),d("1.102")},1100,2000).alert==Alert::StopBreached);
        std::cout<<"FIX_SHADOW_ADAPTER_PASS "<<checks<<"\nEXECUTION_ENABLED false\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<"R146_HOLD "<<e.what()<<" check "<<checks<<"\n";return 2;}
}
