#include "config.hpp"
#include <quickfix/Application.h>
#include <quickfix/Session.h>
#include <quickfix/SessionSettings.h>
#include <quickfix/MessageStore.h>
#include <quickfix/SocketInitiator.h>
#include <condition_variable>
#include <mutex>
#include <sstream>
#include <iostream>
using namespace dukafix;
class Client : public FIX::Application {
    std::mutex mu;
    std::condition_variable cv;
    Config config;
    State state;
    Journal journal;
    int64_t fe=0,te=0;
    uint64_t fg=0,tg=0;
    bool failed=false,closing=false;
    int64_t observations=0,changes=0;
    std::map<std::string,std::pair<int64_t,int64_t>> prices;
    bool feed(const FIX::SessionID& s){return s.getSenderCompID().getValue()==config.feed;}
    Channel channel(const FIX::SessionID& s){return feed(s)?Channel::Feed:Channel::Trade;}
    void fail(){std::lock_guard<std::mutex> l(mu);failed=true;cv.notify_all();}
    void send(FIX::Message m,const FIX::SessionID& s){if(!FIX::Session::sendToTarget(m,s))fail();}
    static int64_t now(){return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();}
public:
    explicit Client(Config c):config(std::move(c)),state(config.account),journal(config.root,config.binding()){}
    void onCreate(const FIX::SessionID&) override {}
    void onLogon(const FIX::SessionID& s) override {
        try{
            std::vector<FIX::Message> requests;
            {std::lock_guard<std::mutex> l(mu);if(failed||closing)return;
                if(feed(s)){
                    fg=state.connect(Channel::Feed);fe=journal.epoch(Channel::Feed);prices.clear();
                    int i=0;for(auto& p:config.pairs){
                        auto id="r"+std::to_string(fe)+"-"+std::to_string(++i);
                        state.subscribe(fg,p,id,1);requests.push_back(subscription(id,p,1));
                    }
                }else{tg=state.connect(Channel::Trade);te=journal.epoch(Channel::Trade);requests.push_back(account_request());requests.push_back(mass_status("i"+std::to_string(te)));}
            }
            for(auto& m:requests)send(m,s);
        }catch(...){fail();}
    }
    void onLogout(const FIX::SessionID& s) override {
        std::lock_guard<std::mutex> l(mu);state.disconnect(channel(s),feed(s)?fg:tg);if(!closing)failed=true;cv.notify_all();
    }
    // Authentication fixture only; actual provisioned authentication profile is not yet available.
    void toAdmin(FIX::Message& m,const FIX::SessionID&) override {
        if(type(m)=="A"){set(m,141,"Y");}
    }
    void toApp(FIX::Message& m,const FIX::SessionID& s) throw(FIX::DoNotSend) override {
        if(!allowed_readonly(type(m),feed(s))||(has(m.getHeader(),43)&&get(m.getHeader(),43)=="Y"))throw FIX::DoNotSend();
    }
    void fromAdmin(const FIX::Message& m,const FIX::SessionID&) throw(FIX::FieldNotFound,FIX::IncorrectDataFormat,FIX::IncorrectTagValue,FIX::RejectLogon) override {
        if(type(m)=="3")fail();
    }
    void fromApp(const FIX::Message& m,const FIX::SessionID& s) throw(FIX::FieldNotFound,FIX::IncorrectDataFormat,FIX::IncorrectTagValue,FIX::UnsupportedMessageType) override {
        std::lock_guard<std::mutex> l(mu);
        if(failed||closing)return;
        Outcome result=Outcome::Hold;
        try{
            auto ep=feed(s)?fe:te;
            journal.event(ep,m);result=state.ingest(channel(s),feed(s)?fg:tg,m,now());
            if(result==Outcome::Accepted&&feed(s)&&type(m)=="W"){
                auto v=state.view();auto p=get(m,55);auto it=v.books.find(p);
                if(it!=v.books.end()&&v.instruments.count(p)&&v.instruments.at(p)=="1"){
                    auto& b=it->second.book;
                    auto x=std::make_pair(b.bids.front().price,b.asks.front().price);
                    auto old=prices.find(p);if(old!=prices.end()&&old->second!=x)++changes;
                    prices[p]=x;++observations;
                    journal.accepted_book(ep,m);
                }
            }
        }catch(...){failed=true;}
        if(result==Outcome::Hold||result==Outcome::IgnoredOld)failed=true;
        cv.notify_all();
    }
    bool wait(){
        std::unique_lock<std::mutex> l(mu);
        cv.wait_for(l,std::chrono::seconds(config.seconds),[&]{return failed;});
        auto v=state.view();
        bool all=true;for(auto& p:config.pairs)all&=state.receipt_recent(p,now(),10000);
        bool ok=!failed&&v.feed.online&&v.trade.online&&!v.feed.hold&&!v.trade.hold&&v.account_seen&&all;
        std::cout<<"FIX_READ_ONLY "<<(ok?"OBSERVED":"HOLD")<<"\nBOOKS "<<v.books.size()<<"\nOBSERVATIONS "<<observations<<"\nPRICE_CHANGES "<<changes
            <<"\nACCOUNT_SEEN "<<v.account_seen<<"\nEXPOSURES_OBSERVED "<<v.exposures.size()<<"\nORDERS_OBSERVED "<<v.orders.size()
            <<"\nUNRESOLVED "<<journal.unresolved()<<"\nRECONCILIATION_COMPLETE false\nEXECUTION_ENABLED false\n";
        closing=true;return ok;
    }
    bool offline(){
        std::lock_guard<std::mutex> l(mu);auto v=state.view();
        return !v.feed.online&&!v.trade.online&&v.books.empty()&&!v.account_seen&&v.exposures.empty()&&v.orders.empty();
    }
};
int main(int argc,char** argv){
    try{
        umask(077);require(argc==2,"private fixture config");
        std::ifstream input(argv[1]);auto c=Config::read(input);
        // Until broker-specific authentication is qualified, only mock identities are admitted.
        require(c.feed=="MOCK_FEED"&&c.trade=="MOCK_TRADE"&&c.target=="MOCK_SERVER"&&c.account=="MOCK_TRADE","fixture identity required");
        std::stringstream settings;
        settings<<"[DEFAULT]\nConnectionType=initiator\nReconnectInterval=600\nStartTime=00:00:00\nEndTime=00:00:00\nHeartBtInt=30\nUseDataDictionary=Y\nDataDictionary="<<c.dictionary<<"\nResetOnLogon=Y\nResetOnLogout=N\nResetOnDisconnect=N\nSocketConnectHost=127.0.0.1\nPersistMessages=N\n";
        settings<<"[SESSION]\nBeginString=FIX.4.4\nSenderCompID="<<c.feed<<"\nTargetCompID="<<c.target<<"\nSocketConnectPort="<<c.feed_port<<"\n";
        settings<<"[SESSION]\nBeginString=FIX.4.4\nSenderCompID="<<c.trade<<"\nTargetCompID="<<c.target<<"\nSocketConnectPort="<<c.trade_port<<"\n";
        FIX::SessionSettings cfg(settings);FIX::MemoryStoreFactory stores;Client app(c);FIX::SocketInitiator initiator(app,stores,cfg);
        initiator.start();bool ok=app.wait();initiator.stop();require(ok&&app.offline(),"mock session hold");
        std::cout<<"FIX_LOCAL_LOGOUT_STALE_PASS\n";return 0;
    }catch(...){std::cerr<<"FIX_READONLY_HOLD\n";return 2;}
}
