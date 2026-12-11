#include "valuation.hpp"
#include <iostream>
using namespace dukafix;
using namespace dukafix::audit;
int checks=0;
void check(bool x){require(x,"assertion");++checks;}
risk::I d(const char* x){return decimal(x);}
int main(){
    try{
        std::vector<ObservedExposure> e={{"EUR/USD",d("1000"),d("1.1"),d("1.10002"),1000,1000},{"GBP/USD",-d("1000"),d("1.25"),d("1.25002"),1000,1000},{"USD/JPY",d("1000"),d("150"),d("150.003"),1000,1000}};
        auto a=observed(e,1100,2000,5000);
        check(a.observed_values_valid);check(a.observed_gross_usd==d("3350.04"));
        check(!a.inventory_complete&&!a.execution_enabled);
        auto b=e;b[1].receipt=0;check(!observed(b,3000,2000,5000).observed_values_valid);
        b=e;b[1].exposure_receipt=0;check(!observed(b,6000,10000,5000).observed_values_valid);
        b=e;b[1].bid=0;check(!observed(b,1100,2000,5000).observed_values_valid);
        b=e;b[1].pair="XAU/USD";check(!observed(b,1100,2000,5000).observed_values_valid);
        b=e;b[1].pair="EUR/USD";check(!observed(b,1100,2000,5000).observed_values_valid);
        b=e;b[1].amount=std::numeric_limits<risk::I>::min();check(!observed(b,1100,2000,5000).observed_values_valid);
        b=e;b[1].amount=0;b[1].bid=0;b[1].ask=0;check(observed(b,1100,2000,5000).observed_values_valid);
        a=observed({},1100,2000,5000);check(a.observed_values_valid&&!a.inventory_complete&&a.observed_gross_usd==0);
        std::cout<<"OBSERVED_GROSS_VALUATION_PASS "<<checks<<"\nFIXTURE_GROSS_USD 3350.04\nEXECUTION_ENABLED false\n";return 0;
    }catch(...){return 2;}
}
