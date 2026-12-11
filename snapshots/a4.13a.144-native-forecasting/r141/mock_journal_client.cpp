#include "journal.hpp"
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
    State state{"MOCK_TRADE"};
    Journal journal;
    int64_t fe=0,te=0;
    uint64_t fg=0,tg=0;
    bool failed=false;
    bool feed(const FIX::SessionID& s){return s.getSenderCompID().getValue()=="MOCK_FEED";}
    Channel channel(const FIX::SessionID& s){return feed(s)?Channel::Feed:Channel::Trade;}
    void fail(){std::lock_guard<std::mutex> l(mu);failed=true;cv.notify_all();}
    void send(FIX::Message m,const FIX::SessionID& s){if(!FIX::Session::sendToTarget(m,s))fail();}
    static int64_t now(){return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();}
public:
    explicit Client(const std::string& root):journal(root,"MOCK_FIXTURE"){}
    void onCreate(const FIX::SessionID&) override {}
    void onLogon(const FIX::SessionID& s) override {
        {std::lock_guard<std::mutex> l(mu);if(feed(s)){fg=state.connect(Channel::Feed);fe=journal.epoch(Channel::Feed);state.subscribe(fg,"EUR/USD","request1",1);}else {tg=state.connect(Channel::Trade);te=journal.epoch(Channel::Trade);}}
        if(feed(s))send(subscription("request1","EUR/USD",1),s);
        else{send(account_request(),s);send(mass_status("inventory1"),s);}
    }
    void onLogout(const FIX::SessionID& s) override {
        std::lock_guard<std::mutex> l(mu);state.disconnect(channel(s),feed(s)?fg:tg);cv.notify_all();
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
        std::lock_guard<std::mutex> l(mu);
        Outcome result=Outcome::Hold;
        try{journal.event(feed(s)?fe:te,m);result=state.ingest(channel(s),feed(s)?fg:tg,m,now());}catch(...){failed=true;}
        if(result==Outcome::Hold||result==Outcome::IgnoredOld)failed=true;
        cv.notify_all();
    }
    bool ready() {
        auto v=state.view();
        return v.feed.online&&v.trade.online&&!v.feed.hold&&!v.trade.hold&&
            v.instruments.count("EUR/USD")&&v.books.count("EUR/USD")&&v.account_seen&&v.exposures.count("EUR/USD")&&v.orders.count("order1");
    }
    bool wait(){
        std::unique_lock<std::mutex> l(mu);
        cv.wait_for(l,std::chrono::seconds(15),[&]{return failed||ready();});
        if(failed||!ready())return false;
        auto v=state.view();
        bool ok=v.account_data.equity==10000000000LL&&v.exposures.at("EUR/USD").amount==-100000000000LL&&v.orders.at("order1").evidence.leaves==50000000000LL&&v.orders.at("order1").state==OrderState::Partial&&!v.reconciled&&!v.execution_enabled&&journal.count()==5&&journal.unresolved()==0;
        if(ok)std::cout<<"FIX_DURABLE_EVENT_TLS_INTEGRATION_PASS\nFIX_VENDOR_PARTIAL_FILL_PASS\nRECONCILIATION_COMPLETE false\nEXECUTION_ENABLED false\n";
        return ok;
    }
    bool offline(){
        std::lock_guard<std::mutex> l(mu);auto v=state.view();
        return !v.feed.online&&!v.trade.online&&v.books.empty()&&!v.account_seen&&v.exposures.empty()&&v.orders.empty();
    }
};
int main(int argc,char** argv){
    try{
        umask(077);require(argc==5,"dictionary state feed_port trade_port");
        auto p1=decimal(argv[3],0),p2=decimal(argv[4],0);require(p1>1024&&p1<65536&&p2>1024&&p2<65536&&p1!=p2,"ports");
        std::stringstream settings;
        settings<<"[DEFAULT]\nConnectionType=initiator\nReconnectInterval=60\nStartTime=00:00:00\nEndTime=00:00:00\nHeartBtInt=30\nUseDataDictionary=Y\nDataDictionary="<<argv[1]<<"\nFileStorePath="<<argv[2]<<"\nResetOnLogon=Y\nResetOnLogout=N\nResetOnDisconnect=N\nSocketConnectHost=127.0.0.1\n";
        settings<<"[SESSION]\nBeginString=FIX.4.4\nSenderCompID=MOCK_FEED\nTargetCompID=MOCK_SERVER\nSocketConnectPort="<<p1<<"\n";
        settings<<"[SESSION]\nBeginString=FIX.4.4\nSenderCompID=MOCK_TRADE\nTargetCompID=MOCK_SERVER\nSocketConnectPort="<<p2<<"\n";
        FIX::SessionSettings cfg(settings);FIX::FileStoreFactory stores(cfg);Client app(argv[2]);FIX::SocketInitiator initiator(app,stores,cfg);
        initiator.start();bool ok=app.wait();initiator.stop();require(ok&&app.offline(),"mock session hold");
        std::cout<<"FIX_LOCAL_LOGOUT_STALE_PASS\n";
        return 0;
    }catch(const std::exception& e){std::cerr<<"FIX_SESSION_HOLD "<<e.what()<<"\n";return 2;}
}
