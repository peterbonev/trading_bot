#pragma once
#include <quickfix/Message.h>
#include <quickfix/DataDictionary.h>
#include <quickfix/Group.h>
#include <quickfix/SessionID.h>
#include <algorithm>
#include <cstdint>
#include <limits>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>
namespace dukafix {
inline void require(bool yes,const char* why){if(!yes)throw std::runtime_error(why);}
inline std::string get(const FIX::FieldMap& f,int tag){return f.getField(tag);}
inline bool has(const FIX::FieldMap& f,int tag){return f.isSetField(tag);}
inline void set(FIX::FieldMap& f,int tag,const std::string& value){f.setField(tag,value);}
inline std::string type(const FIX::Message& m){return get(m.getHeader(),35);}
inline FIX::Message message(const std::string& t){FIX::Message m;set(m.getHeader(),8,"FIX.4.4");set(m.getHeader(),35,t);return m;}
inline bool symbol(const std::string& s){
    return s.size()==7&&s[3]=='/'&&std::all_of(s.begin(),s.begin()+3,[](char c){return c>='A'&&c<='Z';})&&
    std::all_of(s.begin()+4,s.end(),[](char c){return c>='A'&&c<='Z';})&&s.substr(0,3)!=s.substr(4);
}
inline bool identifier(const std::string& s){return !s.empty()&&s.size()<=80&&std::all_of(s.begin(),s.end(),[](char c){return (c>='a'&&c<='z')||(c>='A'&&c<='Z')||(c>='0'&&c<='9')||c=='-'||c=='_';});}
// Exact fixed decimal parsing; no truncation, exponent, float or undefined signed overflow.
inline int64_t decimal(const std::string& s,unsigned scale=8){
    require(!s.empty()&&s.size()<=40&&scale<=8,"decimal syntax");
    size_t i=0;bool neg=s[0]=='-';if(neg)++i;
    require(i<s.size(),"decimal empty");
    bool dot=false,whole=false;unsigned fraction=0;uint64_t value=0;
    for(;i<s.size();++i){char c=s[i];if(c=='.'){require(!dot&&whole&&i+1<s.size()&&scale>0,"decimal point");dot=true;continue;}
        require(c>='0'&&c<='9',"decimal digit");
        if(dot){require(++fraction<=scale,"decimal precision");}else whole=true;
        require(value<=(uint64_t(std::numeric_limits<int64_t>::max())-unsigned(c-'0'))/10,"decimal overflow");
        value=value*10+unsigned(c-'0');
    }
    require(whole,"decimal whole");
    while(fraction++<scale){require(value<=uint64_t(std::numeric_limits<int64_t>::max())/10,"decimal overflow");value*=10;}
    return neg?-int64_t(value):int64_t(value);
}
inline FIX::Message subscription(const std::string& id,const std::string& pair,int depth,bool subscribe=true){
    require(identifier(id)&&symbol(pair)&&depth>=1&&depth<=5,"subscription arguments");
    auto m=message("V");set(m,262,id);set(m,263,subscribe?"1":"2");set(m,264,std::to_string(depth));set(m,265,"0");
    FIX::Group bid(267,269);set(bid,269,"0");m.addGroup(bid);
    FIX::Group ask(267,269);set(ask,269,"1");m.addGroup(ask);
    FIX::Group sym(146,55);set(sym,55,pair);m.addGroup(sym);return m;
}
inline FIX::Message account_request(){return message("U7");}
inline FIX::Message mass_status(const std::string& id){
    require(identifier(id),"request identifier");auto m=message("AF");set(m,584,id);set(m,585,"7");return m;
}
struct Level {int64_t price,size;std::string time;};
struct Book {std::string pair,request;std::vector<Level> bids,asks;int64_t sequence;std::string sending_time;};
inline Book snapshot(const FIX::Message& m,const std::string& expected,const std::string& request,int depth){
    require(type(m)=="W"&&symbol(expected)&&get(m,55)==expected&&depth>=1&&depth<=5,"snapshot identity");
    require(!has(m,262)||get(m,262)==request,"snapshot request mismatch");
    Book b{expected,request,{}, {},decimal(get(m.getHeader(),34),0),get(m.getHeader(),52)};
    auto n=decimal(get(m,268),0);require(n>=2&&n<=2*depth,"snapshot size");
    require(b.sequence>0&&!b.sending_time.empty(),"snapshot header");
    for(int k=1;k<=n;++k){
        FIX::Group g(268,269);m.getGroup(k,g);auto side=get(g,269);
        require(side=="0"||side=="1","snapshot side");
        Level l{decimal(get(g,270)),decimal(get(g,271)),get(g,273)};
        require(l.price>0&&l.size>0&&!l.time.empty(),"snapshot value");
        auto& v=side=="0"?b.bids:b.asks;v.push_back(l);
        require(v.size()<=size_t(depth),"snapshot depth");
    }
    require(!b.bids.empty()&&!b.asks.empty(),"snapshot missing side");
    auto descending=[](const Level& a,const Level& b){return a.price>b.price;};
    auto ascending=[](const Level& a,const Level& b){return a.price<b.price;};
    std::sort(b.bids.begin(),b.bids.end(),descending);std::sort(b.asks.begin(),b.asks.end(),ascending);
    require(b.bids.front().price<=b.asks.front().price,"crossed book");
    return b;
}
struct Account {std::string currency;int64_t equity,margin,leverage;};
inline Account account(const FIX::Message& m,const std::string& expected){
    require(type(m)=="U2"&&get(m,7004)==expected,"account identity");
    Account a{get(m,15),decimal(get(m,7007)),decimal(get(m,7006)),decimal(get(m,7005),0)};
    require(a.currency.size()==3&&std::all_of(a.currency.begin(),a.currency.end(),[](char c){return c>='A'&&c<='Z';})&&a.leverage>0,"account value");return a;
}
struct Exposure {std::string pair;int64_t amount,price;};
inline Exposure exposure(const FIX::Message& m,const std::string& expected){
    require(type(m)=="U3"&&get(m,7004)==expected,"exposure identity");
    Exposure e{get(m,55),decimal(get(m,7008)),decimal(get(m,44))};
    require(symbol(e.pair)&&(e.amount==0?e.price>=0:e.price>0),"exposure value");return e;
}
// Broker status 2 does not establish full fill; this is evidence, not a local fill mutation.
struct OrderEvidence {std::string order,execution,pair,status,exec_type;int64_t cumulative,leaves,average;};
inline OrderEvidence execution(const FIX::Message& m){
    require(type(m)=="8","execution type");
    OrderEvidence e{get(m,37),get(m,17),get(m,55),get(m,39),get(m,150),decimal(get(m,14)),decimal(get(m,151)),decimal(get(m,6))};
    require(!e.order.empty()&&!e.execution.empty()&&symbol(e.pair)&&e.cumulative>=0&&e.leaves>=0&&e.average>=0,"execution value");return e;
}
inline bool allowed_readonly(const std::string& t,bool feed){return feed?t=="V":t=="AF"||t=="U7";}
}
