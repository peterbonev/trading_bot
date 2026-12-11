#pragma once
#include "../r145/risk.hpp"
namespace dukafix { namespace audit {
struct ObservedExposure {
    std::string pair;
    risk::I amount,bid,ask,receipt,exposure_receipt;
};
struct Valuation {
    risk::I observed_gross_usd=0;
    bool observed_values_valid=false,inventory_complete=false,execution_enabled=false;
};
// Read-only gross notional subtotal. A quote observation is not an executable quote.
// No sizing, order construction, position mutation or transport.
inline Valuation observed(const std::vector<ObservedExposure>& exposures,risk::I now,risk::I age,risk::I exposure_age){
    Valuation result;
    try{
        require(now>=0&&age>=0&&exposure_age>=0&&exposures.size()<=10000,"valuation limits");
        std::set<std::string> seen;
        risk::I gross=0;
        for(auto& x:exposures){
            require(seen.insert(x.pair).second&&symbol(x.pair),"exposure identity");
            require(risk::recent(x.exposure_receipt,now,exposure_age),"stale exposure");
            if(x.amount==0)continue;
            require(x.bid>0&&x.ask>=x.bid&&risk::recent(x.receipt,now,age),"quote unknown");
            gross=risk::add(gross,risk::gross(x.pair,risk::abs_qty(x.amount),x.ask));
        }
        result.observed_gross_usd=gross;result.observed_values_valid=true;
    }catch(const std::exception&){/* No partial subtotal promoted to a valid valuation. */}
    return result;
}
}}
