#include "../r141/journal.hpp"
#include <iostream>
using namespace dukafix;
int checks=0;
void check(bool yes){require(yes,"assertion");++checks;}
template<class F> void reject(F fn){try{fn();}catch(const std::exception&){++checks;return;}throw std::runtime_error("expected rejection");}
int main(int argc,char** argv){
    try{
        umask(077);require(argc==2,"private fixture directory");
        int64_t f,t;
        auto w=message("W");set(w.getHeader(),34,"1");set(w.getHeader(),52,"20261130-12:00:00.000");set(w,55,"EUR/USD");set(w,262,"r1");
        for(int i=0;i<2;++i){FIX::Group g(268,269);set(g,269,std::to_string(i));set(g,270,i?"1.10002":"1.1");set(g,271,"10000");set(g,273,"12:00:00.000");w.addGroup(g);}
        auto order=message("D");set(order,11,"fixture-order");set(order,55,"EUR/USD");set(order,54,"1");set(order,40,"1");set(order,38,"1000");
        {
            Journal j(argv[1],"EPOCH_TEST");
            f=j.epoch(Channel::Feed);t=j.epoch(Channel::Trade);check(f!=t);
            check(j.event(f,w));j.end_epoch(f,"TRANSPORT_LOST");
            reject([&]{j.event(f,w);});reject([&]{j.accepted_book(f,w);});
            reject([&]{j.end_epoch(f,"CONTROLLED");});reject([&]{j.end_epoch(t,"INVALID");});
            reject([&]{j.end_epoch(t+100,"CONTROLLED");});
            j.end_epoch(t,"PEER_TEARDOWN");reject([&]{j.intent(t,order);});
            check(j.unresolved()==0);check(j.count()==1);
        }
        {
            Journal j(argv[1],"EPOCH_TEST");
            reject([&]{j.event(f,w);});reject([&]{j.intent(t,order);});
            auto next=j.epoch(Channel::Feed);check(next>t);
            check(j.event(next,w));j.accepted_book(next,w);j.end_epoch(next,"CONTROLLED");
            check(j.count()==2);
        }
        std::cout<<"FIX_CLOSED_EPOCH_FENCE_PASS "<<checks<<"\n";
    }catch(...){std::cerr<<"FIX_EPOCH_HOLD\n";return 2;}
}
