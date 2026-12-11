#include "journal.hpp"
#include "orders.hpp"
#include <quickfix/Application.h>
#include <quickfix/Session.h>
#include <quickfix/SessionSettings.h>
#include <quickfix/FileStore.h>
#include <quickfix/SocketInitiator.h>
#include <condition_variable>
#include <iostream>
using namespace dukafix;
// Only a local synthetic FIX session with hardcoded test CompIDs and test values.
// No broker configuration, live credentials, or externally supplied order parameters.
class Fixture : public FIX::Application {
    Journal journal;
    std::mutex mu;
    std::condition_variable cv;
    int64_t epoch=0;
    int stage=0;
    bool failed=false;
    FIX::Message current;
    std::string ts="20261130-12:00:00.000";
    FIX::Message initial(){
        return full_new({{"fixture-new","EUR/USD","1","2","1500","1.09","0.5",ts,"1"},""});
    }
    void submit(FIX::Message m,const FIX::SessionID& s){
        {std::lock_guard<std::mutex> l(mu);journal.intent(epoch,m);current=m;}
        if(!FIX::Session::sendToTarget(m,s)){std::lock_guard<std::mutex> l(mu);failed=true;cv.notify_all();}
    }
public:
    explicit Fixture(const std::string& root):journal(root,"MOCK_LIFECYCLE_FIXTURE"){}
    void onCreate(const FIX::SessionID&) override {}
    void onLogon(const FIX::SessionID& s) override {
        try{{std::lock_guard<std::mutex> l(mu);epoch=journal.epoch(Channel::Trade);}submit(initial(),s);}
        catch(...){std::lock_guard<std::mutex> l(mu);failed=true;cv.notify_all();}
    }
    void onLogout(const FIX::SessionID&) override {std::lock_guard<std::mutex> l(mu);if(stage<4)failed=true;cv.notify_all();}
    void toAdmin(FIX::Message&,const FIX::SessionID&) override {}
    void toApp(FIX::Message& m,const FIX::SessionID& s) throw(FIX::DoNotSend) override {
        auto t=type(m);
        if(s.getSenderCompID().getValue()!="MOCK_LIFECYCLE"||s.getTargetCompID().getValue()!="MOCK_SERVER"||
            (t!="D"&&t!="F"&&t!="G")||(has(m.getHeader(),43)&&get(m.getHeader(),43)=="Y"))throw FIX::DoNotSend();
    }
    void fromAdmin(const FIX::Message&,const FIX::SessionID&) throw(FIX::FieldNotFound,FIX::IncorrectDataFormat,FIX::IncorrectTagValue,FIX::RejectLogon) override {}
    void fromApp(const FIX::Message& m,const FIX::SessionID& s) throw(FIX::FieldNotFound,FIX::IncorrectDataFormat,FIX::IncorrectTagValue,FIX::UnsupportedMessageType) override {
        try{
            FIX::Message next;bool send_next=false;
            {std::lock_guard<std::mutex> l(mu);
                require(type(m)=="8"&&stage<4,"unexpected fixture message");
                journal.event(epoch,m);journal.confirm_fixture(epoch,current,m);require(journal.unresolved()==0,"fixture unresolved");
                auto r=order_row(m);++stage;
                if(stage==1){next=full_replace(r,{{"fixture-amend","EUR/USD","1","2","1500","1.08","0.5",ts,""},""});send_next=true;}
                else if(stage==2){next=full_cancel(r,"fixture-cancel");send_next=true;}
                else if(stage==3){next=full_new({{"fixture-market","EUR/USD","2","1","1000","","0.5",ts,""},""});send_next=true;}
                cv.notify_all();
            }
            if(send_next)submit(next,s);
        }catch(...){std::lock_guard<std::mutex> l(mu);failed=true;cv.notify_all();}
    }
    bool wait(){
        std::unique_lock<std::mutex> l(mu);cv.wait_for(l,std::chrono::seconds(15),[&]{return failed||stage==4;});
        return !failed&&stage==4&&journal.count()==4&&journal.unresolved()==0;
    }
};
int main(int argc,char** argv){
    try{
        umask(077);require(argc==4,"dictionary fixture_directory fixture_port");auto p=decimal(argv[3],0);require(p>1024&&p<65536,"port");
        std::stringstream settings;
        settings<<"[DEFAULT]\nConnectionType=initiator\nReconnectInterval=60\nStartTime=00:00:00\nEndTime=00:00:00\nHeartBtInt=30\nUseDataDictionary=Y\nDataDictionary="<<argv[1]<<"\nFileStorePath="<<argv[2]<<"\nResetOnLogon=Y\nSocketConnectHost=127.0.0.1\n";
        settings<<"[SESSION]\nBeginString=FIX.4.4\nSenderCompID=MOCK_LIFECYCLE\nTargetCompID=MOCK_SERVER\nSocketConnectPort="<<p<<"\n";
        FIX::SessionSettings cfg(settings);FIX::FileStoreFactory stores(cfg);Fixture app(argv[2]);FIX::SocketInitiator client(app,stores,cfg);
        client.start();bool ok=app.wait();client.stop();require(ok,"fixture lifecycle");
        std::cout<<"FIX_MOCK_NEW_REPLACE_CANCEL_MARKET_RECEIPTS_PASS\n";return 0;
    }catch(const std::exception&){std::cerr<<"FIX_MOCK_LIFECYCLE_HOLD\n";return 2;}
}
