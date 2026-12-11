#pragma once
#include "risk.hpp"
namespace dukafix { namespace risk {
enum class Alert { FlatObserved, Monitor, StopBreached, TargetReached, HoldUnknown };
struct ExitPlan {
    uint64_t trade_generation;
    I amount,stop,target;
};
struct Observation {
    Alert alert=Alert::HoldUnknown;
    I close_price=0;
    bool execution_enabled=false;
    std::string reason;
};
// Exit detection only, deliberately independent of entry risk budget.
// Does not send a close, cancel orders, or assert that protection is broker-side.
inline Observation monitor(const View& v,const std::string& pair,const ExitPlan& x,I now,I quote_age){
    Observation o;
    try{
        require(v.trade.online&&!v.trade.hold&&v.account_seen,"trade state unknown");
        require(v.trade.generation==x.trade_generation,"obsolete exit plan");
        auto it=v.exposures.find(pair);
        require(it!=v.exposures.end()&&it->second.pair==pair,"exposure unknown");
        auto amount=it->second.amount;
        if(amount==0){o.alert=Alert::FlatObserved;return o;}
        require(amount==x.amount&&x.stop>0&&x.target>0,"exposure changed or invalid plan");
        bool buy=amount>0;
        require(buy?x.stop<x.target:x.stop>x.target,"exit plan geometry");
        auto p=prices(v,pair,now,quote_age);
        o.close_price=buy?p.first:p.second;
        if(buy?o.close_price<=x.stop:o.close_price>=x.stop)o.alert=Alert::StopBreached;
        else if(buy?o.close_price>=x.target:o.close_price<=x.target)o.alert=Alert::TargetReached;
        else o.alert=Alert::Monitor;
    }catch(const std::exception& e){o.reason=e.what();}
    return o;
}
}}
