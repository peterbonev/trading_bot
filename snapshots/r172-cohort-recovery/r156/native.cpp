#include "../r145/risk.hpp"
#include <iostream>
using namespace dukafix;
using namespace dukafix::risk;

// Diagnostic only. Projection is not broker-reconciled, and no FIX message is constructed.
int main(){
    try{
        std::string mode,pair,sleeve,extra;
        I fe,te,fs,ts,seq,bid,ask,receipt,now,equity,margin,leverage,account_at,stop,target,factor,cap,unresolved,qa,aa,signal,quote;
        require(bool(std::cin>>mode>>pair>>sleeve>>fe>>te>>fs>>ts>>seq>>bid>>ask>>receipt>>now>>equity>>margin>>leverage>>account_at>>stop>>target>>factor>>cap>>unresolved>>qa>>aa>>signal>>quote)&&mode=="R156_FIXTURE_ONLY","input frame");
        require(!(std::cin>>extra),"trailing input");
        require(fe>0&&te>0&&fs>=seq&&seq>0&&ts>0&&receipt>=0&&account_at>=0&&now>=receipt&&now>=account_at,"observation metadata");
        require(signal>=0&&quote>=signal&&quote-signal<=60000,"signal chronology");
        require(bid>0&&ask>=bid&&equity>0&&margin>=0&&leverage>0&&cap>0&&unresolved==0,"portfolio input");
        require(qa>=1&&qa<=2000&&aa>=1&&aa<=5000,"fixture freshness bounds");
        bool buy=sleeve=="LONG_A"||sleeve=="LONG_B";
        require(buy||sleeve=="SHORT_A"||sleeve=="SHORT_B","sleeve");
        require(factor==5000||factor==10000,"factor");
        // Same illustrative fixed-point policy as R145/test_risk.cpp. Not broker terms.
        Rule eur{1000*scale,1000*scale,5000*scale,1000,10000};
        Rule jpy{1000*scale,1000*scale,5000*scale,100000,1000000};
        Policy p{{{"EUR/USD",eur},{"GBP/USD",eur},{"USD/JPY",jpy}},qa,aa,100,2*scale,4*scale,5000*scale,20*scale,20,5,scale/10};
        require(p.rules.count(pair),"unsupported instrument");
        View v;v.feed={uint64_t(fe),true,false,fs};v.trade={uint64_t(te),true,false,ts};
        v.account_seen=true;v.account_received_ms=account_at;v.account_data={"USD",equity,margin,leverage};
        v.instruments[pair]="1";
        v.books[pair]={Book{pair,"",{{bid,0,""}},{{ask,0,""}},seq,""},receipt};
        // R155 required observed flatness and no active orders before projection.
        // Omitted inventory is not asserted complete; risk functions never grant execution.
        v.reconciled=false;v.execution_enabled=false;
        Proposal q{pair,buy?"1":"2",0,stop,target};
        auto base=size(v,p,q,{},now,unresolved,cap);
        SizeResult reduced;
        if(base.quantity>0){
            p.max_trade_loss=I(Wide(p.max_trade_loss)*factor/10000);
            auto reduced_cap=I(Wide(base.quantity)*factor/10000);
            reduced=size(v,p,q,{},now,unresolved,reduced_cap);
        }
        require(!base.diagnostic.execution_enabled&&!reduced.diagnostic.execution_enabled&&reduced.quantity<=base.quantity,"diagnostic boundary");
        const auto& d=reduced.diagnostic;
        bool pass=reduced.quantity>0&&d.math_pass;
        std::cout<<"R156_DIAGNOSTIC "<<base.quantity<<' '<<reduced.quantity<<' '<<int(pass)<<' '
            <<(pass?d.planned_loss:0)<<' '<<(pass?d.gross_usd:0)<<' '<<(pass?d.additional_margin:0)<<" HOLD false\n";
        return 0;
    }catch(const std::exception&){std::cout<<"R156_INPUT_HOLD\n";return 2;}
}
