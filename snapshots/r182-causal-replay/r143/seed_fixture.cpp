#include "../r141/journal.hpp"
#include <iostream>
// Local regression fixture: seed an unresolved synthetic intent, never transmit.
int main(int argc,char** argv){
    using namespace dukafix;
    try{
        umask(077);require(argc==2,"fixture state");
        Journal j(argv[1],"MOCK_SERVER|MOCK_FEED|MOCK_TRADE|MOCK_TRADE");
        auto e=j.epoch(Channel::Trade);
        auto m=message("D");set(m,11,"unresolved-fixture");set(m,55,"EUR/USD");set(m,54,"1");set(m,40,"1");set(m,38,"1000");
        j.intent(e,m);j.end_epoch(e,"HOLD");require(j.unresolved()==1,"fixture");
        std::cout<<"FIX_UNRESOLVED_FIXTURE_SEEDED\n";return 0;
    }catch(...){return 2;}
}
