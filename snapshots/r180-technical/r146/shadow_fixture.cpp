#define main r145_fixture_test_main
#include "../r145/test_risk.cpp"
#undef main
#include "adapter.hpp"
using namespace dukafix::bridge;
int main(int argc,char** argv){
    try{
        require(argc==2,"dictionary");FIX::DataDictionary dd(argv[1]);
        auto v=fixture();auto p=fixture_policy();
        Signal s{"fixture-shadow","EUR/USD","",0,0,1000,1,d("1.1"),d("1.10002"),0,0,d("5000"),1,1,0,true,true};
        require(bool(std::cin>>s.sleeve>>s.signal_ms>>s.quote_ms>>s.stop>>s.target>>s.factor_bp),"fixture frame");
        std::string extra;require(!(std::cin>>extra),"trailing frame");
        auto r=prepare(v,p,s,{},1100,0,"20261130-12:00:00.000");
        if(!r.draft_present){std::cout<<"SHADOW_HOLD "<<r.reason<<"\n";return 2;}
        auto& m=r.draft;auto& h=m.getHeader();set(h,49,"MOCK");set(h,56,"TEST");set(h,34,"1");set(h,52,"20261130-12:00:00.000");
        FIX::Message parsed(m.toString(),dd,true);dd.validate(parsed);
        require(type(parsed)=="D"&&!r.execution_enabled,"shadow invariant");
        std::cout<<"SHADOW_FIX_DRAFT "<<get(parsed,54)<<" "<<get(parsed,38)<<"\nEXECUTION_ENABLED false\n";
        return 0;
    }catch(...){std::cerr<<"SHADOW_FIXTURE_HOLD\n";return 2;}
}
