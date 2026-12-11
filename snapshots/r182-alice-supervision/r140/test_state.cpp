#include "order_messages.hpp"
#include <iostream>
using namespace dukafix;
int checks=0;
void check(bool x){require(x,"assertion");++checks;}
template<class F> void reject(F fn){try{fn();}catch(const std::exception&){++checks;return;}throw std::runtime_error("expected rejection");}
FIX::Message wire(FIX::Message m,const FIX::DataDictionary& dd,int seq){
    auto& h=m.getHeader();set(h,49,"MOCK");set(h,56,"TEST");set(h,34,std::to_string(seq));set(h,52,"20261130-12:00:00.000");
    FIX::Message p(m.toString(),dd,true);dd.validate(p);return p;
}
FIX::Message instrument(std::string status="1"){auto m=message("AI");set(m,55,"EUR/USD");set(m,117,"q");set(m,537,status);return m;}
FIX::Message book(){
    auto w=message("W");set(w,55,"EUR/USD");set(w,262,"r1");
    for(int i=0;i<2;++i){FIX::Group g(268,269);set(g,269,std::to_string(i));set(g,270,i?"1.10002":"1.1");set(g,271,"10000");set(g,273,"12:00:00.000");w.addGroup(g);}
    return w;
}
FIX::Message account_msg(std::string name="TEST"){auto m=message("U2");set(m,7004,name);set(m,15,"USD");set(m,7005,"100");set(m,7006,"95");set(m,7007,"100");return m;}
FIX::Message order(std::string id,std::string status,std::string cum,std::string left){
    auto m=message("8");set(m,37,"order1");set(m,17,id);set(m,11,"client1");set(m,55,"EUR/USD");set(m,54,"1");set(m,40,"2");set(m,150,"I");set(m,39,status);set(m,38,"1500");set(m,14,cum);set(m,151,left);set(m,6,cum=="0"?"0":"1.1");return m;
}
int main(int argc,char** argv){
    try{
        require(argc==2,"dictionary");FIX::DataDictionary dd(argv[1]);State state("TEST");auto f=state.connect(Channel::Feed),t=state.connect(Channel::Trade);
        state.subscribe(f,"EUR/USD","r1",1);reject([&]{state.subscribe(f,"EUR/USD","r2",1);});reject([&]{state.subscribe(f,"GBP/USD","r1",1);});
        check(state.ingest(Channel::Feed,f,wire(instrument(),dd,1),10)==Outcome::Accepted);
        check(state.ingest(Channel::Feed,f,wire(book(),dd,3),20)==Outcome::Accepted);
        check(state.receipt_recent("EUR/USD",30,10));check(!state.receipt_recent("EUR/USD",31,10));check(!state.receipt_recent("EUR/USD",19,10));
        check(state.ingest(Channel::Trade,t,wire(account_msg(),dd,1),20)==Outcome::Accepted);
        auto p=message("U3");set(p,7004,"TEST");set(p,55,"EUR/USD");set(p,7008,"-1000");set(p,44,"1.1");
        check(state.ingest(Channel::Trade,t,wire(p,dd,2),21)==Outcome::Accepted);
        check(state.view().exposures.at("EUR/USD").amount==-100000000000LL);
        auto pending=wire(order("e1","A","0","1500"),dd,3);
        check(state.ingest(Channel::Trade,t,pending,22)==Outcome::Accepted);
        check(state.view().orders.at("order1").state==OrderState::Pending);
        auto row=state.view().orders.at("order1");
        auto d=Draft{"req1","EUR/USD","1","2","1500","1.09","0.5","20261130-12:00:00.000","1"};
        check(type(wire(draft_new(d),dd,1))=="D");
        auto market=d;market.kind="1";market.price="";market.tif="";
        check(!has(wire(draft_new(market),dd,1),44));market.price="1.1";reject([&]{draft_new(market);});
        auto stop=d;stop.kind="3";check(get(wire(draft_new(stop),dd,1),44)=="1.09");
        auto invalid=d;invalid.slippage="0.3";reject([&]{draft_new(invalid);});invalid=d;invalid.kind="Z";reject([&]{draft_new(invalid);});invalid=d;invalid.qty="0";reject([&]{draft_new(invalid);});
        check(get(wire(draft_cancel(row,"cancel1"),dd,1),41)=="client1");
        d.tif="";check(get(wire(draft_replace(row,d),dd,1),37)=="order1");
        invalid=d;invalid.side="2";reject([&]{draft_replace(row,invalid);});reject([&]{draft_cancel(row,"client1");});
        auto partial=wire(order("e2","2","1000","500"),dd,4);
        check(state.ingest(Channel::Trade,t,partial,23)==Outcome::Accepted);
        check(state.view().orders.at("order1").state==OrderState::Partial);
        check(state.ingest(Channel::Trade,t,partial,24)==Outcome::Duplicate);
        check(state.view().orders.at("order1").evidence.cumulative==100000000000LL);
        reject([&]{draft_cancel(state.view().orders.at("order1"),"cancel2");});
        auto full=wire(order("e3","2","1500","0"),dd,5);
        check(state.ingest(Channel::Trade,t,full,25)==Outcome::Accepted);
        check(state.view().orders.at("order1").state==OrderState::Filled);
        check(!state.view().reconciled&&!state.view().execution_enabled);
        auto retry=order("e4","8","0","0");set(retry,912,"N");
        check(order_row(wire(retry,dd,6)).state==OrderState::RetryUnknown);
        check(state.ingest(Channel::Trade,t,wire(order("e2","2","500","1000"),dd,6),26)==Outcome::Hold);
        check(state.view().trade.hold&&state.view().orders.empty()&&!state.view().account_seen);
        check(state.receipt_recent("EUR/USD",30,10));
        state.disconnect(Channel::Feed,f);check(!state.receipt_recent("EUR/USD",30,10));
        auto f2=state.connect(Channel::Feed);check(f2>f);
        check(state.ingest(Channel::Feed,f,wire(book(),dd,4),40)==Outcome::IgnoredOld);
        state.subscribe(f2,"EUR/USD","r1",1);
        check(state.ingest(Channel::Feed,f2,wire(book(),dd,1),40)==Outcome::Accepted);
        check(!state.receipt_recent("EUR/USD",40,10));
        check(state.ingest(Channel::Feed,f2,wire(instrument(),dd,2),41)==Outcome::Accepted);
        check(state.receipt_recent("EUR/USD",41,10));
        check(state.ingest(Channel::Feed,f2,wire(instrument("2"),dd,3),42)==Outcome::Accepted);
        check(!state.receipt_recent("EUR/USD",42,10));
        check(state.ingest(Channel::Feed,f2,wire(book(),dd,4),43)==Outcome::Accepted);
        check(!state.receipt_recent("EUR/USD",43,10));
        check(state.ingest(Channel::Feed,f2,wire(instrument(),dd,5),44)==Outcome::Accepted);
        check(!state.receipt_recent("EUR/USD",44,10));
        check(state.ingest(Channel::Feed,f2,wire(book(),dd,6),45)==Outcome::Accepted);
        check(state.receipt_recent("EUR/USD",45,10));
        check(state.ingest(Channel::Feed,f2,wire(book(),dd,6),46)==Outcome::Hold);
        check(state.view().feed.hold&&state.view().books.empty());
        auto t2=state.connect(Channel::Trade);check(t2>t&&!state.view().account_seen&&state.view().exposures.empty());
        check(state.ingest(Channel::Trade,t,wire(account_msg(),dd,1),50)==Outcome::IgnoredOld);
        check(state.ingest(Channel::Trade,t2,wire(account_msg("FOREIGN"),dd,1),51)==Outcome::Hold);
        check(!state.view().reconciled&&!state.view().execution_enabled);
        auto t3=state.connect(Channel::Trade);
        auto p2=wire(order("n1","A","0","1500"),dd,1);
        check(state.ingest(Channel::Trade,t3,p2,60)==Outcome::Accepted);
        auto p3=wire(order("n2","2","1000","500"),dd,2);
        check(state.ingest(Channel::Trade,t3,p3,61)==Outcome::Accepted);
        check(state.ingest(Channel::Trade,t3,wire(order("n3","2","500","1000"),dd,3),62)==Outcome::Hold);
        auto t4=state.connect(Channel::Trade);
        auto notice=message("U1");set(notice,7004,"TEST");set(notice,7003,"3");set(notice,58,"fixture alert");
        check(state.ingest(Channel::Trade,t4,wire(notice,dd,1),63)==Outcome::Hold);
        auto canceled=order("cancelled","4","0","0");set(canceled,54,"7");
        check(order_row(wire(canceled,dd,1)).state==OrderState::Canceled);
        auto rejected=order("rejected","8","0","0");set(rejected,912,"Y");
        check(order_row(wire(rejected,dd,1)).state==OrderState::Rejected);
        reject([&]{order_row(wire(order("badfill","2","1000","400"),dd,1));});
        check(!allowed_readonly("D",false)&&!allowed_readonly("F",false)&&!allowed_readonly("G",false));
        std::cout<<"FIX_STATE_AND_ORDER_DRAFT_PASS "<<checks<<"\n";
    }catch(const std::exception& e){std::cerr<<"FIX_R140_HOLD "<<e.what()<<"\n";return 2;}
}
