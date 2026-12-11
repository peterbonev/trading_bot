#include "valuation.hpp"
#include <iostream>
using namespace dukafix;
using namespace dukafix::audit;
// Offline test fixture, no session or command interface.
int main(){
    try{
        std::string mode;int64_t now,count;
        require(bool(std::cin>>mode>>now>>count)&&mode=="OBSERVED_ONLY"&&count>=0&&count<=10000,"fixture header");
        std::vector<ObservedExposure> rows;
        for(int64_t i=0;i<count;++i){
            ObservedExposure x{};
            require(bool(std::cin>>x.pair>>x.amount>>x.bid>>x.ask>>x.receipt>>x.exposure_receipt),"fixture row");rows.push_back(x);
        }
        std::string extra;require(!(std::cin>>extra),"fixture trailing input");
        auto r=observed(rows,now,2000,5000);
        std::cout<<"OBSERVED_VALID "<<r.observed_values_valid<<"\nOBSERVED_GROSS_FIXED "<<r.observed_gross_usd<<"\nINVENTORY_COMPLETE false\nEXECUTION_ENABLED false\n";
        return r.observed_values_valid?0:2;
    }catch(...){return 2;}
}
