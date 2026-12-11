#pragma once
#include "../r145/monitor.hpp"
#include "../r141/orders.hpp"
namespace dukafix { namespace bridge {
using risk::I; using risk::Wide;
// Offline shadow handoff; not an authenticated strategy signal or execution permit.
struct Signal {
    std::string id,pair,sleeve;
    I signal_ms,quote_ms,received_ms,sequence,bid,ask,stop,target,cap;
    uint64_t feed_generation,trade_generation;
    int factor_bp;
    bool deterministic,blockers_clear;
};
struct Decision {
    I quantity=0;
    risk::Result diagnostic;
    bool draft_present=false,execution_enabled=false;
    FIX::Message draft;
    std::string reason;
};
inline Decision prepare(const View& v,const risk::Policy& p,const Signal& s,
    const std::map<std::string,risk::Protection>& protection,I now,I unresolved,const std::string& transaction_time){
    Decision result;
    try{
        require(identifier(s.id)&&s.deterministic&&s.blockers_clear,"upstream veto");
        require(s.factor_bp==5000||s.factor_bp==10000,"model veto or invalid factor");
        bool buy=s.sleeve=="LONG_A"||s.sleeve=="LONG_B";
        require(buy||s.sleeve=="SHORT_A"||s.sleeve=="SHORT_B","sleeve");
        require(s.signal_ms>=0&&s.quote_ms>=s.signal_ms&&s.quote_ms-s.signal_ms<=60000,"signal/quote causality or expiry");
        require(v.feed.generation==s.feed_generation&&v.trade.generation==s.trade_generation&&s.feed_generation>0&&s.trade_generation>0,"generation mismatch");
        auto px=risk::prices(v,s.pair,now,p.quote_age_ms);
        auto& b=v.books.at(s.pair);
        require(b.book.sequence==s.sequence&&s.sequence>0&&b.received_ms==s.received_ms&&px.first==s.bid&&px.second==s.ask,"quote binding changed");
        // Separate wall-clock signal stamps and local monotonic receipt clock.
        // No claim that wall-clock quote_ms is authenticated by this reducer.
        risk::Proposal q{s.pair,buy?"1":"2",0,s.stop,s.target};
        auto base=risk::size(v,p,q,protection,now,unresolved,s.cap);
        require(base.quantity>0,"deterministic risk rejects minimum");
        auto reduced=p;
        reduced.max_trade_loss=I(Wide(p.max_trade_loss)*s.factor_bp/10000);
        auto cap=I(Wide(base.quantity)*s.factor_bp/10000);
        auto sized=risk::size(v,reduced,q,protection,now,unresolved,cap);
        result.diagnostic=sized.diagnostic;
        require(sized.quantity>0&&sized.quantity<=base.quantity,"reduced risk rejects minimum");
        auto slippage=risk::ceildiv(Wide(p.slippage_pips_10),1);
        require(slippage%5==0,"FIX half-pip slippage incompatible");
        auto slip=std::to_string(slippage/10)+"."+std::to_string(slippage%10);
        // No attachment of local stop/target to D: protection contract remains unknown.
        auto m=full_new({{s.id,s.pair,q.side,"1",fixed(sized.quantity),"",slip,transaction_time,""},""});
        result.quantity=sized.quantity;result.draft=m;result.draft_present=true;result.reason="SHADOW_DRAFT_ONLY";
    }catch(const std::exception& e){result.reason=e.what();}
    return result;
}
}}
