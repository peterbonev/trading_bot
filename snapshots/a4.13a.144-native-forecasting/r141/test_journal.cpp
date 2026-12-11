#include "journal.hpp"
#include "orders.hpp"
#include <iostream>
#include <sys/wait.h>
using namespace dukafix;
int checks=0;
void check(bool x){require(x,"assertion");++checks;}
template<class F> void reject(F fn){try{fn();}catch(const std::exception&){++checks;return;}throw std::runtime_error("expected rejection");}
FIX::Message wire(FIX::Message m,const FIX::DataDictionary& dd,int seq){
    auto& h=m.getHeader();set(h,49,"MOCK");set(h,56,"TEST");set(h,34,std::to_string(seq));set(h,52,"20261130-12:00:00.000");
    FIX::Message p(m.toString(),dd,true);dd.validate(p);return p;
}
int main(int argc,char** argv){
    try{
        require(argc==3,"dictionary and private directory");umask(077);FIX::DataDictionary dd(argv[1]);std::string root=argv[2];
        auto d=FullDraft{{"cmd1","EUR/USD","1","2","1500","1.09","0.5","20261130-12:00:00.000","6"},"20261201-12:00:00.000"};
        auto m=wire(full_new(d),dd,1);check(get(m,126)==d.expiry);check(get(m,59)=="6");
        auto q=d;q.order.kind="Q";q.order.tif="";q.order.slippage="";check(get(wire(full_new(q),dd,1),40)=="Q");
        q.order.tif="1";reject([&]{full_new(q);});
        auto s=d;s.order.kind="3";s.order.slippage="";check(!has(wire(full_new(s),dd,1),7011));
        s.order.tif="3";reject([&]{full_new(s);});
        auto z=wire(close_candidate({"EUR/USD",-150000000000LL,110000000},"close1",d.order.time),dd,1);
        check(get(z,40)=="Z"&&get(z,54)=="1"&&get(z,38)=="1500");
        z=wire(close_candidate({"EUR/USD",100050000000LL,110000000},"close2",d.order.time),dd,1);
        check(get(z,54)=="2"&&get(z,38)=="1000.5");reject([&]{close_candidate({"EUR/USD",0,0},"x",d.order.time);});
        auto row=OrderRow{{"ord1","exec1","EUR/USD","B","I",0,150000000000LL,0},"1","old1","Q",OrderState::Executing};
        check(type(wire(full_cancel(row,"cancel1"),dd,1))=="F");q.order.tif="";check(get(wire(full_replace(row,q),dd,1),40)=="Q");
        auto notice=message("U1");set(notice,7004,"TEST");set(notice,7003,"0");set(notice,58,"PRIVATE_TEXT_NOT_PERSISTED");
        notice=wire(notice,dd,1);
        int64_t ep;
        {
            Journal j(root,"MOCK");ep=j.epoch(Channel::Trade);
            check(j.event(ep,notice));check(!j.event(ep,notice));check(j.count()==1);
            auto altered=notice;set(altered,7003,"1");reject([&]{j.event(ep,altered);});
            reject([&]{Journal another(root,"MOCK");});
            check(Journal::normalized(notice).find("PRIVATE_TEXT_NOT_PERSISTED")==std::string::npos);
            reject([&]{j.event(ep,message("A"));});
            check(j.unresolved()==0);
            auto ex=message("8");set(ex,37,"ord");set(ex,17,"exec");set(ex,55,"EUR/USD");set(ex,54,"1");set(ex,150,"I");set(ex,39,"2");set(ex,14,"1000");set(ex,151,"0");set(ex,6,"1.1");
            check(j.event(ep,wire(ex,dd,2)));
            auto ep2=j.epoch(Channel::Trade);
            check(j.event(ep2,wire(ex,dd,1)));
            auto conflict=ex;set(conflict,14,"999");
            reject([&]{j.event(ep2,wire(conflict,dd,2));});
            check(j.count()==3);
        }
        // Actual crash-style process termination after an intent commits, no destructors.
        pid_t child=fork();require(child>=0,"fork");
        if(child==0){try{Journal j(root,"MOCK");j.intent(ep,m);_exit(0);}catch(...){_exit(2);}}
        int status=0;require(waitpid(child,&status,0)==child,"wait");check(WIFEXITED(status)&&WEXITSTATUS(status)==0);
        {
            Journal j(root,"MOCK");check(j.unresolved()==1&&j.count()==3);check(j.epoch(Channel::Trade)>ep);
            reject([&]{j.intent(ep,m);});auto another=m;set(another,11,"cmd2");reject([&]{j.intent(ep,another);});
        }
        reject([&]{Journal bad(root,"FOREIGN");});
        std::cout<<"FIX_JOURNAL_ORDER_EXTENSION_PASS "<<checks<<"\n";
    }catch(const std::exception& e){std::cerr<<"FIX_JOURNAL_HOLD "<<e.what()<<"\n";return 2;}
}
