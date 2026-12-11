#pragma once
#include "../r141/journal.hpp"
#include <fstream>
namespace dukafix {
struct Config {
    std::string feed,trade,target,account,dictionary,root;
    int feed_port=0,trade_port=0,seconds=0;
    std::vector<std::string> pairs;
    static Config read(std::istream& in){
        Config c;std::string mode,ports,span,pairs;
        require(bool(std::getline(in,mode))&&mode=="READ_ONLY","mode");
        for(auto p:{&c.feed,&c.trade,&c.target,&c.account,&c.dictionary,&c.root,&ports,&span,&pairs})
            require(bool(std::getline(in,*p))&&!p->empty()&&p->size()<=512&&p->find_first_of("\r\x01")==std::string::npos,"config field");
        require(identifier(c.feed)&&identifier(c.trade)&&identifier(c.target)&&identifier(c.account)&&c.feed!=c.trade,"session identity");
        require(c.dictionary.front()=='/'&&c.root.front()=='/'&&c.dictionary.find_first_of("\n\r")==std::string::npos,"paths");
        auto pos=ports.find(' ');require(pos!=std::string::npos,"ports");
        auto a=decimal(ports.substr(0,pos),0),b=decimal(ports.substr(pos+1),0),d=decimal(span,0);
        require(a>1024&&a<65536&&b>1024&&b<65536&&a!=b&&d>=1&&d<=300,"bounds");
        c.feed_port=int(a);c.trade_port=int(b);c.seconds=int(d);
        std::istringstream ps(pairs);std::string p;std::set<std::string> seen;
        while(ps>>p){require(symbol(p)&&seen.insert(p).second&&seen.size()<=20,"symbols");c.pairs.push_back(p);}
        require(!c.pairs.empty()&&in.peek()==EOF,"configuration end");return c;
    }
    std::string binding()const{return target+"|"+feed+"|"+trade+"|"+account;}
};
}
