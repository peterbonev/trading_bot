#include "protocol.hpp"
#include <quickfix/Application.h>
#include <quickfix/Session.h>
#include <quickfix/SessionSettings.h>
#include <quickfix/FileStore.h>
#include <quickfix/SocketInitiator.h>
#include <condition_variable>
#include <mutex>
#include <sstream>
#include <iostream>
using namespace dukafix;
class Client : public FIX::Application {
    std::mutex mu;
    std::condition_variable cv;
    bool feed_online=false,trade_online=false,failed=false,ai=false,book=false,acct=false,pos=false,report=false;
    int64_t last_seq=0;
    int64_t equity=0,net=0,leaves=0;
    bool feed(const FIX::SessionID& s){return s.getSenderCompID().getValue()=="MOCK_FEED";}
    void fail(){std::lock_guard<std::mutex> l(mu);failed=true;cv.notify_all();}
    void send(FIX::Message m,const FIX::SessionID& s){if(!FIX::Session::sendToTarget(m,s))fail();}
public:
    void onCreate(const FIX::SessionID&) override {}
    void onLogon(const FIX::SessionID& s) override {
        {std::lock_guard<std::mutex> l(mu);(feed(s)?feed_online:trade_online)=true;}
        if(feed(s))send(subscription("request1","EUR/USD",1),s);
        else{send(account_request(),s);send(mass_status("inventory1"),s);}
    }
    void onLogout(const FIX::SessionID& s) override {
        std::lock_guard<std::mutex> l(mu);
        if(feed(s)){feed_online=false;book=false;ai=false;}
        else{trade_online=false;acct=false;pos=false;report=false;}
        cv.notify_all();
    }
    void toAdmin(FIX::Message& m,const FIX::SessionID&) override {
        if(type(m)=="A"){set(m,553,"fixture");set(m,554,"fixture-not-a-secret");set(m,141,"Y");}
    }
    void toApp(FIX::Message& m,const FIX::SessionID& s) throw(FIX::DoNotSend) override {
        if(!allowed_readonly(type(m),feed(s))||(has(m.getHeader(),43)&&get(m.getHeader(),43)=="Y"))throw FIX::DoNotSend();
    }
    void fromAdmin(const FIX::Message& m,const FIX::SessionID&) throw(FIX::FieldNotFound,FIX::IncorrectDataFormat,FIX::IncorrectTagValue,FIX::RejectLogon) override {
        if(type(m)=="3")fail();
    }
    void fromApp(const FIX::Message& m,const FIX::SessionID& s) throw(FIX::FieldNotFound,FIX::IncorrectDataFormat,FIX::IncorrectTagValue,FIX::UnsupportedMessageType) override {
        try{
            std::lock_guard<std::mutex> l(mu);
            auto t=type(m);
            if(feed(s)&&t=="AI"){require(get(m,55)=="EUR/USD"&&get(m,537)=="1","instrument");ai=true;}
            else if(feed(s)&&t=="W"){
                auto b=snapshot(m,"EUR/USD","request1",1);require(b.sequence>last_seq,"sequence");last_seq=b.sequence;book=true;
            }else if(!feed(s)&&t=="U2"){auto a=account(m,"MOCK_TRADE");equity=a.equity;acct=true;}
            else if(!feed(s)&&t=="U3"){auto p=exposure(m,"MOCK_TRADE");net=p.amount;pos=true;}
            else if(!feed(s)&&t=="8"){auto e=execution(m);leaves=e.leaves;report=true;}
            else throw std::runtime_error("unexpected message");
            cv.notify_all();
        }catch(...){fail();}
    }
    bool wait(){
        std::unique_lock<std::mutex> l(mu);
        cv.wait_for(l,std::chrono::seconds(15),[&]{return failed||(feed_online&&trade_online&&ai&&book&&acct&&pos&&report);});
        bool ok=!failed&&feed_online&&trade_online&&ai&&book&&acct&&pos&&report&&equity==10000000000LL&&net==-100000000000LL&&leaves==50000000000LL;
        if(ok)std::cout<<"FIX_DUAL_SESSION_READONLY_PASS\nFIX_MARKET_SNAPSHOT_PASS\nFIX_ACCOUNT_EXPOSURE_ORDER_EVIDENCE_PASS\nRECONCILIATION_COMPLETE false\nEXECUTION_ENABLED false\n";
        return ok;
    }
    bool offline(){
        std::lock_guard<std::mutex> l(mu);return !feed_online&&!trade_online&&!book&&!acct&&!pos&&!report;
    }
};
int main(int argc,char** argv){
    try{
        require(argc==5,"dictionary state feed_port trade_port");
        auto p1=decimal(argv[3],0),p2=decimal(argv[4],0);require(p1>1024&&p1<65536&&p2>1024&&p2<65536&&p1!=p2,"ports");
        std::stringstream settings;
        settings<<"[DEFAULT]\nConnectionType=initiator\nReconnectInterval=60\nStartTime=00:00:00\nEndTime=00:00:00\nHeartBtInt=30\nUseDataDictionary=Y\nDataDictionary="<<argv[1]<<"\nFileStorePath="<<argv[2]<<"\nResetOnLogon=Y\nResetOnLogout=N\nResetOnDisconnect=N\nSocketConnectHost=127.0.0.1\n";
        settings<<"[SESSION]\nBeginString=FIX.4.4\nSenderCompID=MOCK_FEED\nTargetCompID=MOCK_SERVER\nSocketConnectPort="<<p1<<"\n";
        settings<<"[SESSION]\nBeginString=FIX.4.4\nSenderCompID=MOCK_TRADE\nTargetCompID=MOCK_SERVER\nSocketConnectPort="<<p2<<"\n";
        FIX::SessionSettings cfg(settings);FIX::FileStoreFactory stores(cfg);Client app;FIX::SocketInitiator initiator(app,stores,cfg);
        initiator.start();bool ok=app.wait();initiator.stop();require(ok&&app.offline(),"mock session hold");
        std::cout<<"FIX_LOCAL_LOGOUT_STALE_PASS\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<"FIX_SESSION_HOLD "<<e.what()<<"\n";return 2;}
}
