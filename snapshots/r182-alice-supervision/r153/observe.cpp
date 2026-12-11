#include "../r142/config.hpp"
#include "../r148/pipe.hpp"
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
    EventPipe pipe;
    int64_t fe=0,te=0;
    uint64_t fg=0,tg=0;
    bool failed=false,closing=false,fatal=false,retry_candidate=false;
    bool saw_feed=false,saw_trade=false;
    int64_t feed_end=0,trade_end=0;
    int64_t observations=0,changes=0;
    std::map<std::string,std::pair<int64_t,int64_t>> prices;
    bool feed(const FIX::SessionID& s){return s.getSenderCompID().getValue()==config.feed;}
    Channel channel(const FIX::SessionID& s){return feed(s)?Channel::Feed:Channel::Trade;}
    void fail(){std::lock_guard<std::mutex> l(mu);failed=true;fatal=true;cv.notify_all();}
    void send(FIX::Message m,const FIX::SessionID& s){if(!FIX::Session::sendToTarget(m,s))fail();}
    static std::string hexid(const std::string& value){
        require(!value.empty()&&value.size()<=64,"execution identifier bounds");
        static const char* hex="0123456789abcdef";std::string out;
        for(unsigned char c:value){out+=hex[c>>4];out+=hex[c&15];}return out;
    }
    static int64_t now(){return std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now().time_since_epoch()).count();}
public:
    explicit Client(Config c,int fd):config(std::move(c)),state(config.account),journal(config.root,config.binding()),pipe(fd){}
    void onCreate(const FIX::SessionID&) override {}
    void onLogon(const FIX::SessionID& s) override {
        try{
            std::vector<FIX::Message> requests;
            {std::lock_guard<std::mutex> l(mu);if(failed||closing)return;
                if(feed(s)){
                    require(!saw_feed,"unexpected internal reconnect");saw_feed=true;fg=state.connect(Channel::Feed);fe=journal.epoch(Channel::Feed);pipe.emit("BEGIN F "+std::to_string(fe));prices.clear();
                    int i=0;for(auto& p:config.pairs){
                        auto id="r"+std::to_string(fe)+"-"+std::to_string(++i);
                        state.subscribe(fg,p,id,1);requests.push_back(subscription(id,p,1));
                    }
                }else{require(!saw_trade,"unexpected internal reconnect");saw_trade=true;tg=state.connect(Channel::Trade);te=journal.epoch(Channel::Trade);pipe.emit("BEGIN T "+std::to_string(te));requests.push_back(account_request());requests.push_back(mass_status("i"+std::to_string(te)));}
            }
            for(auto& m:requests)send(m,s);
        }catch(...){fail();}
    }
    void onLogout(const FIX::SessionID& s) override {
        std::lock_guard<std::mutex> l(mu);
        try{
            auto v=state.view();
            // The first unexpected outage determines retry eligibility. Never retry
            // initial connection failure, protocol rejection or uncertain commands.
            bool first_loss=!closing&&!failed;
            if(first_loss){
                bool fresh=true;
                for(auto& p:config.pairs)fresh&=state.receipt_recent(p,now(),10000);
                retry_candidate=v.feed.online&&v.trade.online&&!v.feed.hold&&!v.trade.hold&&v.account_seen&&fresh&&journal.unresolved()==0;
                failed=true;
            }
            auto ep=feed(s)?fe:te;
            auto& ended=feed(s)?feed_end:trade_end;
            state.disconnect(channel(s),feed(s)?fg:tg);
            if(ep>0&&ended!=ep){
                auto reason=fatal?"HOLD":first_loss?"TRANSPORT_LOST":failed?"PEER_TEARDOWN":"CONTROLLED";
                journal.end_epoch(ep,reason);ended=ep;
                pipe.emit(std::string("END ")+(feed(s)?"F ":"T ")+std::to_string(ep)+" "+reason);
            }
        }catch(...){failed=true;fatal=true;}
        cv.notify_all();
    }
    // Authentication fixture only; actual provisioned authentication profile is not yet available.
    void toAdmin(FIX::Message& m,const FIX::SessionID&) override {
        if(type(m)=="A"){set(m,141,"Y");}
    }
    void toApp(FIX::Message& m,const FIX::SessionID& s) throw(FIX::DoNotSend) override {
        if(!allowed_readonly(type(m),feed(s))||(has(m.getHeader(),43)&&get(m.getHeader(),43)=="Y"))throw FIX::DoNotSend();
    }
    void fromAdmin(const FIX::Message& m,const FIX::SessionID&) throw(FIX::FieldNotFound,FIX::IncorrectDataFormat,FIX::IncorrectTagValue,FIX::RejectLogon) override {
        auto t=type(m);
        if(t=="3")fail();
        else if(t=="5"){
            std::lock_guard<std::mutex> l(mu);
            if(!closing){failed=true;fatal=true;cv.notify_all();}
        }
    }
    void fromApp(const FIX::Message& m,const FIX::SessionID& s) throw(FIX::FieldNotFound,FIX::IncorrectDataFormat,FIX::IncorrectTagValue,FIX::UnsupportedMessageType) override {
        std::lock_guard<std::mutex> l(mu);
        if(failed||closing)return;
        Outcome result=Outcome::Hold;
        try{
            auto ep=feed(s)?fe:te;
            auto receipt=now();journal.event(ep,m);result=state.ingest(channel(s),feed(s)?fg:tg,m,receipt);
            if(result==Outcome::Accepted&&feed(s)&&type(m)=="AI"){
                auto p=get(m,55),status=get(m,537);
                pipe.emit("AI "+std::to_string(ep)+" "+get(m.getHeader(),34)+" "+p+" "+status+" "+std::to_string(receipt));
            }
            if(result==Outcome::Accepted&&feed(s)&&type(m)=="W"){
                auto v=state.view();auto p=get(m,55);auto it=v.books.find(p);
                if(it!=v.books.end()&&v.instruments.count(p)&&v.instruments.at(p)=="1"){
                    auto& b=it->second.book;
                    auto x=std::make_pair(b.bids.front().price,b.asks.front().price);
                    auto old=prices.find(p);if(old!=prices.end()&&old->second!=x)++changes;
                    prices[p]=x;++observations;
                    journal.accepted_book(ep,m);
                    pipe.emit("W "+std::to_string(ep)+" "+std::to_string(b.sequence)+" "+p+" "+b.sending_time+" "+std::to_string(x.first)+" "+std::to_string(x.second)+" "+std::to_string(receipt));
                }
            }
            if(result==Outcome::Accepted&&!feed(s)&&type(m)=="U3"){
                auto v=state.view();auto p=get(m,55);auto e=v.exposures.at(p);
                pipe.emit("U3 "+std::to_string(ep)+" "+get(m.getHeader(),34)+" "+p+" "+std::to_string(e.amount)+" "+std::to_string(e.price)+" "+std::to_string(receipt));
            }
            if(result==Outcome::Accepted&&!feed(s)&&type(m)=="U2"){
                auto a=state.view().account_data;
                pipe.emit("U2 "+std::to_string(ep)+" "+get(m.getHeader(),34)+" "+a.currency+" "+std::to_string(a.equity)+" "+std::to_string(a.margin)+" "+std::to_string(a.leverage)+" "+std::to_string(receipt));
            }
            if(result==Outcome::Accepted&&!feed(s)&&type(m)=="8"){
                auto row=order_row(m);auto e=row.evidence;
                // Vendor status and possible retry are carried independently of quantities.
                auto retry=has(m,912)?get(m,912):"-";
                require(retry=="Y"||retry=="N"||retry=="-","retry flag");
                pipe.emit("ER "+std::to_string(ep)+" "+get(m.getHeader(),34)+" "+hexid(e.order)+" "+hexid(e.execution)+" "+e.pair+" "+e.status+" "+row.side+" "+std::to_string(e.cumulative)+" "+std::to_string(e.leaves)+" "+std::to_string(e.average)+" "+retry+" "+std::to_string(receipt));
            }
        }catch(...){failed=true;fatal=true;}
        if(result==Outcome::Hold||result==Outcome::IgnoredOld){failed=true;fatal=true;}
        cv.notify_all();
    }
    int wait(){
        std::unique_lock<std::mutex> l(mu);
        cv.wait_for(l,std::chrono::seconds(config.seconds),[&]{return failed;});
        auto v=state.view();
        bool all=true;for(auto& p:config.pairs)all&=state.receipt_recent(p,now(),10000);
        bool ok=!failed&&v.feed.online&&v.trade.online&&!v.feed.hold&&!v.trade.hold&&v.account_seen&&all;
        std::cout<<"FIX_READ_ONLY "<<(ok?"OBSERVED":"HOLD")<<"\nBOOKS "<<v.books.size()<<"\nOBSERVATIONS "<<observations<<"\nPRICE_CHANGES "<<changes
            <<"\nACCOUNT_SEEN "<<v.account_seen<<"\nEXPOSURES_OBSERVED "<<v.exposures.size()<<"\nORDERS_OBSERVED "<<v.orders.size()
            <<"\nUNRESOLVED "<<journal.unresolved()<<"\nRECONCILIATION_COMPLETE false\nEXECUTION_ENABLED false\n";
        bool retry=failed&&!fatal&&retry_candidate&&journal.unresolved()==0;
        std::cout<<"FIX_RETRY_ELIGIBLE "<<retry<<"\n";
        closing=true;return ok?0:retry?75:2;
    }
    bool has_fatal(){std::lock_guard<std::mutex> l(mu);return fatal;}
    bool offline(){
        std::lock_guard<std::mutex> l(mu);auto v=state.view();
        return !v.feed.online&&!v.trade.online&&v.books.empty()&&!v.account_seen&&v.exposures.empty()&&v.orders.empty()&&(fe==0||fe==feed_end)&&(te==0||te==trade_end);
    }
};
int main(int argc,char** argv){
    try{
        umask(077);require(argc==3,"private fixture config and inherited pipe");auto fd=decimal(argv[2],0);require(fd>=3&&fd<=1048576,"pipe fd");
        std::ifstream input(argv[1]);auto c=Config::read(input);
        // Until broker-specific authentication is qualified, only mock identities are admitted.
        require(c.feed=="MOCK_FEED"&&c.trade=="MOCK_TRADE"&&c.target=="MOCK_SERVER"&&c.account=="MOCK_TRADE","fixture identity required");
        std::stringstream settings;
        settings<<"[DEFAULT]\nConnectionType=initiator\nReconnectInterval=600\nStartTime=00:00:00\nEndTime=00:00:00\nHeartBtInt=30\nUseDataDictionary=Y\nDataDictionary="<<c.dictionary<<"\nResetOnLogon=Y\nResetOnLogout=N\nResetOnDisconnect=N\nSocketConnectHost=127.0.0.1\nPersistMessages=N\n";
        settings<<"[SESSION]\nBeginString=FIX.4.4\nSenderCompID="<<c.feed<<"\nTargetCompID="<<c.target<<"\nSocketConnectPort="<<c.feed_port<<"\n";
        settings<<"[SESSION]\nBeginString=FIX.4.4\nSenderCompID="<<c.trade<<"\nTargetCompID="<<c.target<<"\nSocketConnectPort="<<c.trade_port<<"\n";
        FIX::SessionSettings cfg(settings);FIX::MemoryStoreFactory stores;Client app(c,int(fd));FIX::SocketInitiator initiator(app,stores,cfg);
        initiator.start();int code=app.wait();initiator.stop();require(app.offline(),"mock session hold");
        std::cout<<"FIX_LOCAL_LOGOUT_STALE_PASS\n";return app.has_fatal()?2:code;
    }catch(...){std::cerr<<"FIX_READONLY_HOLD\n";return 2;}
}
