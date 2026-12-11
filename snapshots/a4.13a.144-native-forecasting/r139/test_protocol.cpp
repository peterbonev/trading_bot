#include "protocol.hpp"
#include <iostream>
using namespace dukafix;
int checks=0;
void check(bool x){require(x,"test failure");++checks;}
template<class F> void reject(F fn){try{fn();}catch(const std::exception&){++checks;return;}throw std::runtime_error("expected rejection");}
FIX::Message wire(FIX::Message m,const FIX::DataDictionary& dd){
    auto& h=m.getHeader();set(h,49,"MOCK");set(h,56,"TEST");set(h,34,"1");set(h,52,"20261130-12:00:00.000");
    auto raw=m.toString();FIX::Message parsed(raw,dd,true);dd.validate(parsed);return parsed;
}
int main(int argc,char** argv){
    try{
        require(argc==2,"dictionary path");FIX::DataDictionary dd(argv[1]);
        auto v=wire(subscription("r1","EUR/USD",1),dd);check(get(v,265)=="0");check(v.groupCount(267)==2);check(v.groupCount(146)==1);
        auto u=wire(subscription("r1","EUR/USD",5,false),dd);check(get(u,263)=="2");
        reject([]{subscription("r1","EUR/USD",6);});reject([]{subscription("r1","EURUSD",1);});
        auto a=wire(account_request(),dd);check(type(a)=="U7"&&!has(a,1));auto ms=wire(mass_status("r2"),dd);check(get(ms,585)=="7");
        check(decimal("1.23456789")==123456789);check(decimal("-1000")==-100000000000LL);
        reject([]{decimal("1.000000001");});reject([]{decimal("1e3");});reject([]{decimal("9223372036854775808",0);});reject([]{decimal(".1");});
        auto w=message("W");set(w,55,"EUR/USD");set(w,262,"r1");
        FIX::Group bid(268,269);set(bid,269,"0");set(bid,270,"1.10000");set(bid,271,"1000000");set(bid,273,"12:00:00.000");w.addGroup(bid);
        FIX::Group ask(268,269);set(ask,269,"1");set(ask,270,"1.10002");set(ask,271,"1000000");set(ask,273,"12:00:00.000");w.addGroup(ask);
        auto parsed=wire(w,dd);auto b=snapshot(parsed,"EUR/USD","r1",1);check(b.bids[0].price==110000000);check(b.asks[0].price==110002000);check(b.bids[0].size==100000000000000LL);
        reject([&]{snapshot(parsed,"GBP/USD","r1",1);});reject([&]{snapshot(parsed,"EUR/USD","bad",1);});
        auto bad=w;bad.removeGroup(2,ask);reject([&]{snapshot(wire(bad,dd),"EUR/USD","r1",1);});
        set(ask,270,"1.09000");bad=w;bad.replaceGroup(2,ask);reject([&]{snapshot(wire(bad,dd),"EUR/USD","r1",1);});
        auto ac=message("U2");set(ac,7004,"TEST");set(ac,15,"USD");set(ac,7005,"100");set(ac,7006,"95");set(ac,7007,"100");
        auto account_row=account(wire(ac,dd),"TEST");check(account_row.equity==10000000000LL);check(account_row.leverage==100);
        reject([&]{account(wire(ac,dd),"OTHER");});
        auto pos=message("U3");set(pos,7004,"TEST");set(pos,55,"EUR/USD");set(pos,7008,"-1000");set(pos,44,"1.1");
        check(exposure(wire(pos,dd),"TEST").amount==-100000000000LL);reject([&]{exposure(wire(pos,dd),"OTHER");});
        auto ex=message("8");set(ex,37,"order1");set(ex,17,"exec1");set(ex,55,"EUR/USD");set(ex,54,"1");set(ex,150,"2");set(ex,39,"2");set(ex,14,"1000");set(ex,151,"500");set(ex,6,"1.1");
        auto evidence=execution(wire(ex,dd));check(evidence.leaves==50000000000LL);check(evidence.cumulative==100000000000LL);
        check(!allowed_readonly("D",false)&&!allowed_readonly("F",false)&&!allowed_readonly("G",false));check(!allowed_readonly("U7",true)&&!allowed_readonly("V",false));check(allowed_readonly("V",true)&&allowed_readonly("AF",false));
        auto corrupt=parsed.toString();corrupt[corrupt.size()-3]=corrupt[corrupt.size()-3]=='0'?'1':'0';reject([&]{FIX::Message invalid(corrupt,dd,true);});
        std::cout<<"FIX_PROTOCOL_PASS "<<checks<<"\n";
    }catch(const std::exception& e){std::cerr<<"FIX_PROTOCOL_HOLD "<<e.what()<<"\n";return 2;}
}
