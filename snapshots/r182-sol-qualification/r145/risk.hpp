#pragma once
#include "../r140/state.hpp"
namespace dukafix { namespace risk {
using I=int64_t;
using Wide=__int128;
constexpr I scale=100000000;
inline I fit(Wide v){require(v>=0&&v<=std::numeric_limits<I>::max(),"risk overflow");return I(v);}
inline I add(I a,I b){require(a>=0&&b>=0,"negative risk");return fit(Wide(a)+b);}
inline I ceildiv(Wide a,I b){require(a>=0&&b>0,"risk division");return fit(a/b+(a%b!=0));}
inline I mul(I a,I b){require(a>=0&&b>=0,"risk multiply");return ceildiv(Wide(a)*b,scale);}
inline I abs_qty(I a){require(a!=std::numeric_limits<I>::min(),"quantity overflow");return a<0?-a:a;}
inline bool recent(I stamp,I now,I age){return stamp>=0&&now>=stamp&&age>=0&&now-stamp<=age;}
struct Rule {I min_qty,step,max_qty,price_tick,pip;};
struct Policy {
    std::map<std::string,Rule> rules;
    I quote_age_ms,account_age_ms,max_leverage,max_trade_loss,max_total_loss,max_gross_usd,margin_reserve,max_spread_pips_10,slippage_pips_10,fee_usd_per_trade;
};
struct Proposal {std::string pair,side;I qty,stop,target;};
struct Protection {
    // Offline plan only. Neither a server-side stop nor a broker receipt.
    uint64_t trade_generation;
    I amount,stop;
};
struct Result {
    bool math_pass=false,execution_enabled=false;
    I planned_loss=0,existing_loss=0,total_loss=0,gross_usd=0,additional_margin=0;
    std::vector<std::string> blockers;
};
inline void policy(const Policy& p){
    require(!p.rules.empty()&&p.quote_age_ms>0&&p.account_age_ms>0&&p.max_leverage>0&&p.max_trade_loss>0&&p.max_total_loss>=p.max_trade_loss&&p.max_gross_usd>0&&p.margin_reserve>=0&&p.max_spread_pips_10>=0&&p.slippage_pips_10>=0&&p.fee_usd_per_trade>=0,"invalid policy");
    for(auto& x:p.rules){
        auto r=x.second;
        require((x.first=="EUR/USD"||x.first=="GBP/USD"||x.first=="USD/JPY")&&r.min_qty>0&&r.step>0&&r.max_qty>=r.min_qty&&r.price_tick>0&&r.pip>0&&r.pip%r.price_tick==0,"invalid rule");
    }
}
inline const Rule& rule(const Policy& p,const std::string& pair){
    auto r=p.rules.find(pair);require(r!=p.rules.end(),"unsupported instrument");return r->second;
}
inline std::pair<I,I> prices(const View& v,const std::string& pair,I now,I age){
    auto b=v.books.find(pair);auto s=v.instruments.find(pair);
    require(v.feed.online&&!v.feed.hold&&b!=v.books.end()&&s!=v.instruments.end()&&s->second=="1","book unavailable");
    require(recent(b->second.received_ms,now,age),"stale receipt");
    auto& x=b->second.book;
    require(x.pair==pair&&!x.bids.empty()&&!x.asks.empty(),"book identity");
    auto bid=x.bids.front().price,ask=x.asks.front().price;
    require(bid>0&&ask>=bid,"bad spread");return {bid,ask};
}
// USD-account conservative conversion of a quote-currency loss.
// USDJPY loss in JPY: use lower of current bid and stressed stop price.
inline I usd_loss(const std::string& pair,I quote_loss,I conversion_bid,I stressed_price){
    if(pair=="EUR/USD"||pair=="GBP/USD")return quote_loss;
    require(pair=="USD/JPY"&&conversion_bid>0&&stressed_price>0,"unsupported conversion");
    return ceildiv(Wide(quote_loss)*scale,std::min(conversion_bid,stressed_price));
}
inline I gross(const std::string& pair,I qty,I price){
    if(pair=="USD/JPY")return qty;
    require(pair=="EUR/USD"||pair=="GBP/USD","unsupported notional");return mul(qty,price);
}
inline Result evaluate(const View& v,const Policy& p,const Proposal& q,const std::map<std::string,Protection>& protections,I now,I unresolved){
    Result out;
    // This component NEVER grants execution, even if a caller fabricates reconciled=true.
    try{
        policy(p);
        require(v.feed.online&&!v.feed.hold&&v.trade.online&&!v.trade.hold&&v.account_seen,"session/account unavailable");
        require(v.account_data.currency=="USD"&&v.account_data.equity>0&&v.account_data.margin>=0&&v.account_data.leverage>0,"USD account required");
        require(recent(v.account_received_ms,now,p.account_age_ms),"stale account receipt");
        require(unresolved==0,"unresolved commands");
        require(q.side=="1"||q.side=="2","side");
        auto r=rule(p,q.pair);
        require(q.qty>=r.min_qty&&q.qty<=r.max_qty&&(q.qty-r.min_qty)%r.step==0,"quantity limits");
        require(q.stop>0&&q.target>0&&q.stop%r.price_tick==0&&q.target%r.price_tick==0,"protective price alignment");
        auto px=prices(v,q.pair,now,p.quote_age_ms);
        auto bid=px.first,ask=px.second;
        require(Wide(ask-bid)*10<=Wide(p.max_spread_pips_10)*r.pip,"spread limit");
        auto slip=ceildiv(Wide(p.slippage_pips_10)*r.pip,10);
        bool buy=q.side=="1";
        require(buy?(q.stop<bid&&q.target>ask):(q.stop>ask&&q.target<bid),"stop/target geometry");
        auto entry=buy?add(ask,slip):bid-slip;
        auto stressed=buy?q.stop-slip:add(q.stop,slip);
        require(entry>0&&stressed>0,"nonpositive stressed price");
        auto distance=buy?entry-stressed:stressed-entry;
        require(distance>0,"stop distance");
        out.planned_loss=add(usd_loss(q.pair,mul(q.qty,distance),bid,stressed),p.fee_usd_per_trade);
        // No risk netting against pending orders or unknown execution states.
        for(auto& x:v.orders){
            auto& o=x.second;
            require((o.state==OrderState::Filled||o.state==OrderState::Canceled||o.state==OrderState::Rejected)&&o.evidence.leaves==0,"active or unknown order");
        }
        for(auto& x:v.exposures){
            auto& e=x.second;require(x.first==e.pair,"exposure identity");
            if(e.amount==0)continue;
            require(e.pair!=q.pair,"existing same-symbol exposure; netting not qualified");
            auto er=rule(p,e.pair);auto ep=prices(v,e.pair,now,p.quote_age_ms);
            auto it=protections.find(e.pair);
            require(it!=protections.end()&&it->second.trade_generation==v.trade.generation&&it->second.amount==e.amount,"missing or stale protection plan");
            auto stop=it->second.stop;auto eslip=ceildiv(Wide(p.slippage_pips_10)*er.pip,10);
            require(stop>0&&stop%er.price_tick==0&&e.price>0,"existing protection geometry");
            bool longpos=e.amount>0;
            require(longpos?stop<ep.first:stop>ep.second,"existing stop breached");
            auto exit=longpos?stop-eslip:add(stop,eslip);
            require(exit>0,"existing stressed price");
            // Drawdown from current executable quote, not historical cost basis.
            auto d=longpos?ep.first-exit:exit-ep.second;
            out.existing_loss=add(out.existing_loss,add(usd_loss(e.pair,mul(abs_qty(e.amount),d),ep.first,exit),p.fee_usd_per_trade));
            out.gross_usd=add(out.gross_usd,gross(e.pair,abs_qty(e.amount),ep.second));
        }
        auto new_gross=gross(q.pair,q.qty,std::max(ask,entry));
        out.gross_usd=add(out.gross_usd,new_gross);
        out.total_loss=add(out.existing_loss,out.planned_loss);
        out.additional_margin=ceildiv(new_gross,std::min(p.max_leverage,v.account_data.leverage));
        require(out.planned_loss<=p.max_trade_loss,"per trade loss limit");
        require(out.total_loss<=p.max_total_loss&&out.total_loss<v.account_data.equity,"portfolio loss limit");
        require(out.gross_usd<=p.max_gross_usd,"gross exposure limit");
        require(add(add(out.additional_margin,p.margin_reserve),out.total_loss)<=v.account_data.margin,"usable margin reserve");
        out.math_pass=true;
    }catch(const std::exception& e){out.blockers.push_back(e.what());}
    if(!v.reconciled)out.blockers.push_back("inventory completeness unqualified");
    out.blockers.push_back("broker protection and margin contract unqualified");
    out.blockers.push_back("execution disabled");
    return out;
}
struct SizeResult {I quantity=0;Result diagnostic;};
// Maximal quantity on the configured grid under the monotone offline model.
// Never rounds a minimum order up or grants permission to transmit.
inline SizeResult size(const View& v,const Policy& p,Proposal q,const std::map<std::string,Protection>& protections,I now,I unresolved,I requested_cap){
    SizeResult answer;
    try{
        policy(p);auto r=rule(p,q.pair);
        auto cap=std::min(r.max_qty,requested_cap);
        require(cap>=r.min_qty,"minimum quantity exceeds requested cap");
        q.qty=r.min_qty;answer.diagnostic=evaluate(v,p,q,protections,now,unresolved);
        if(!answer.diagnostic.math_pass)return answer;
        I lo=0,hi=(cap-r.min_qty)/r.step;
        while(lo<hi){
            I mid=lo+(hi-lo)/2+(hi-lo)%2;
            q.qty=fit(Wide(r.min_qty)+Wide(mid)*r.step);
            if(evaluate(v,p,q,protections,now,unresolved).math_pass)lo=mid;
            else hi=mid-1;
        }
        q.qty=fit(Wide(r.min_qty)+Wide(lo)*r.step);
        answer.diagnostic=evaluate(v,p,q,protections,now,unresolved);
        if(answer.diagnostic.math_pass)answer.quantity=q.qty;
    }catch(const std::exception& e){answer.diagnostic.blockers.push_back(e.what());}
    return answer;
}
}}
