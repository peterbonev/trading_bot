#include "config.hpp"
#include <iostream>
using namespace dukafix;
int checks=0;
void check(bool x){require(x,"assertion");++checks;}
void reject(const std::string& s){try{std::istringstream in(s);Config::read(in);}catch(const std::exception&){++checks;return;}throw std::runtime_error("expected rejection");}
int main(){
    std::string good="READ_ONLY\nMOCK_FEED\nMOCK_TRADE\nMOCK_SERVER\nMOCK_TRADE\n/tmp/dict.xml\n/tmp/state\n12345 12346\n3\nEUR/USD GBP/USD\n";
    std::istringstream in(good);auto c=Config::read(in);check(c.pairs.size()==2);check(c.feed_port==12345&&c.trade_port==12346);check(c.seconds==3);
    auto change=[&](std::string a,std::string b){auto s=good;s.replace(s.find(a),a.size(),b);reject(s);};
    change("READ_ONLY","EXECUTE");change("12345 12346","12345 12345");change("12345 12346","0 12346");change("12345 12346","12345 65536");
    change("\n3\n","\n301\n");change("GBP/USD","EUR/USD");change("GBP/USD","GBPUSD");change("GBP/USD","GBP/GBP");
    change("MOCK_FEED","MOCK_TRADE");change("/tmp/dict.xml","dict.xml");reject(good+"extra\n");
    std::cout<<"FIX_CONFIG_PASS "<<checks<<"\n";
}
