#pragma once
#include "../r139/protocol.hpp"
#include <mutex>
#include <tuple>
namespace dukafix {
enum class Channel { Feed, Trade };
enum class Outcome { Accepted, Duplicate, IgnoredOld, Hold };
enum class OrderState { Pending, Executing, Partial, Filled, Canceled, Rejected, RetryUnknown, Unknown };
struct OrderRow {
    OrderEvidence evidence;
    std::string side,client,kind;
    OrderState state;
};
inline OrderRow order_row(const FIX::Message& m){
    auto e=execution(m);
    require(e.exec_type=="I","vendor execution type");
    auto side=get(m,54);
    require(side=="1"||side=="2"||(side=="7"&&(e.status=="4"||e.status=="8")),"order side");
    auto state=OrderState::Unknown;
    if(e.status=="A")state=OrderState::Pending;
    else if(e.status=="B")state=OrderState::Executing;
    else if(e.status=="2"){
        require(e.cumulative>0&&e.average>0,"invalid filled quantity or price");
        state=e.leaves>0?OrderState::Partial:OrderState::Filled;
    }else if(e.status=="4")state=e.leaves==0?OrderState::Canceled:OrderState::Unknown;
    else if(e.status=="8")state=has(m,912)&&get(m,912)=="N"?OrderState::RetryUnknown:(e.leaves==0?OrderState::Rejected:OrderState::Unknown);
    if(has(m,38)){
        auto qty=decimal(get(m,38));require(qty>0&&e.cumulative<=qty&&e.leaves<=qty-e.cumulative,"order quantity bounds");
        if(state==OrderState::Partial||state==OrderState::Filled)
            require(e.leaves==qty-e.cumulative,"fill conservation");
    }
    return {e,side,has(m,11)?get(m,11):"",has(m,40)?get(m,40):"",state};
}
inline auto identity(const OrderRow& r){
    const auto& e=r.evidence;
    return std::make_tuple(e.order,e.execution,e.pair,e.status,e.exec_type,e.cumulative,e.leaves,e.average,r.side,r.client,r.kind,r.state);
}
struct FeedRow {Book book;int64_t received_ms;};
struct SessionView {
    uint64_t generation=0;bool online=false,hold=false;int64_t seq=0;
};
struct View {
    SessionView feed,trade;
    std::map<std::string,std::string> instruments;
    std::map<std::string,FeedRow> books;
    std::map<std::string,Exposure> exposures;
    std::map<std::string,OrderRow> orders;
    bool account_seen=false;
    int64_t account_received_ms=-1;
    Account account_data{};
    // No broker-certified inventory terminator or execution admission exists.
    bool reconciled=false,execution_enabled=false;
};
class State {
    mutable std::mutex mu;
    View v;
    std::string expected_account;
    std::map<std::string,std::pair<std::string,int>> subscriptions;
    std::map<std::string,OrderRow> seen_exec;
    static constexpr size_t limit=10000;
    SessionView& channel(Channel c){return c==Channel::Feed?v.feed:v.trade;}
    void clear(Channel c){
        if(c==Channel::Feed){v.books.clear();v.instruments.clear();subscriptions.clear();}
        else{v.account_seen=false;v.account_received_ms=-1;v.account_data=Account{};v.exposures.clear();v.orders.clear();seen_exec.clear();}
    }
    void hold(Channel c){channel(c).hold=true;clear(c);}
public:
    explicit State(std::string account):expected_account(std::move(account)){require(!expected_account.empty(),"account");}
    uint64_t connect(Channel c){
        std::lock_guard<std::mutex> l(mu);auto& s=channel(c);
        require(s.generation<std::numeric_limits<uint64_t>::max(),"generation overflow");
        clear(c);s=SessionView{s.generation+1,true,false,0};return s.generation;
    }
    void disconnect(Channel c,uint64_t g){
        std::lock_guard<std::mutex> l(mu);auto& s=channel(c);
        if(s.generation==g){s.online=false;clear(c);}
    }
    void subscribe(uint64_t g,const std::string& pair,const std::string& request,int depth){
        std::lock_guard<std::mutex> l(mu);
        require(v.feed.online&&!v.feed.hold&&g==v.feed.generation&&symbol(pair)&&identifier(request)&&depth>=1&&depth<=5,"subscription state");
        require(subscriptions.size()<limit&&!subscriptions.count(pair),"duplicate subscription");
        for(auto& x:subscriptions)require(x.second.first!=request,"duplicate request id");
        subscriptions.emplace(pair,std::make_pair(request,depth));
    }
    Outcome ingest(Channel c,uint64_t g,const FIX::Message& m,int64_t receive_ms){
        std::lock_guard<std::mutex> l(mu);auto& s=channel(c);
        if(!s.online||s.generation!=g)return Outcome::IgnoredOld;
        if(s.hold)return Outcome::Hold;
        try{
            auto seq=decimal(get(m.getHeader(),34),0);
            require(seq>0&&receive_ms>=0,"event metadata");
            auto t=type(m);
            bool dup=has(m.getHeader(),43)&&get(m.getHeader(),43)=="Y";
            // QuickFIX owns gap detection; application sequence may skip admin frames.
            if(c==Channel::Trade&&t=="8"){
                auto row=order_row(m);auto& e=row.evidence;
                auto it=seen_exec.find(e.execution);
                if(it!=seen_exec.end()){
                    require(identity(it->second)==identity(row),"execution identity collision");
                    if(seq>s.seq)s.seq=seq;
                    return Outcome::Duplicate;
                }
            }
            require(seq>s.seq&&!dup,"late or unqualified replay");
            if(c==Channel::Feed){
                if(t=="AI"){
                    auto pair=get(m,55),status=get(m,537);require(symbol(pair)&&(status=="1"||status=="2"),"instrument status");
                    require(v.instruments.count(pair)||v.instruments.size()<limit,"instrument capacity");
                    auto prev=v.instruments.find(pair);
                    if(status!="1"||(prev!=v.instruments.end()&&prev->second!="1"))v.books.erase(pair);
                    v.instruments[pair]=status;
                }else if(t=="W"){
                    auto pair=get(m,55);auto it=subscriptions.find(pair);
                    require(it!=subscriptions.end(),"unsubscribed snapshot");
                    auto b=snapshot(m,pair,it->second.first,it->second.second);
                    auto status=v.instruments.find(pair);
                    if(status==v.instruments.end()||status->second=="1")v.books[pair]={std::move(b),receive_ms};
                    else v.books.erase(pair);
                }else throw std::runtime_error("feed message not qualified");
            }else{
                if(t=="U2"){v.account_data=account(m,expected_account);v.account_seen=true;v.account_received_ms=receive_ms;}
                else if(t=="U3"){
                    auto p=exposure(m,expected_account);
                    require(v.exposures.count(p.pair)||v.exposures.size()<limit,"exposure capacity");
                    v.exposures[p.pair]=p;
                }else if(t=="8"){
                    auto row=order_row(m);auto& e=row.evidence;
                    require(seen_exec.size()<limit,"execution capacity");
                    auto old=v.orders.find(e.order);
                    if(old!=v.orders.end()){
                        const auto& r=old->second;
                        require(r.evidence.pair==e.pair&&e.cumulative>=r.evidence.cumulative,"order evidence regression");
                        require(r.side==row.side||row.side=="7","order side change unqualified");
                        require(r.state!=OrderState::Filled&&r.state!=OrderState::Canceled&&r.state!=OrderState::Rejected,"terminal transition unqualified");
                    }else require(v.orders.size()<limit,"order capacity");
                    seen_exec.emplace(e.execution,row);v.orders[e.order]=row;
                }else if(t=="U1"){
                    require(get(m,7004)==expected_account,"notification identity");
                    auto p=decimal(get(m,7003),0);require(p>=0&&p<=1,"broker alert or error");
                }else throw std::runtime_error("trade message not qualified");
            }
            s.seq=seq;return Outcome::Accepted;
        }catch(...){hold(c);return Outcome::Hold;}
    }
    View view() const {std::lock_guard<std::mutex> l(mu);return v;}
    // Local monotonic receipt age only, NOT broker timestamp or executable freshness.
    bool receipt_recent(const std::string& pair,int64_t now,int64_t age)const{
        std::lock_guard<std::mutex> l(mu);
        auto b=v.books.find(pair);auto i=v.instruments.find(pair);
        return v.feed.online&&!v.feed.hold&&b!=v.books.end()&&i!=v.instruments.end()&&i->second=="1"&&age>=0&&now>=b->second.received_ms&&now-b->second.received_ms<=age;
    }
};
}
