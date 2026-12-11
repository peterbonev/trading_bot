#pragma once
#include "../r140/order_messages.hpp"
namespace dukafix {
// All constructors here are wire drafts, not admission or transmission.
struct FullDraft {
    Draft order;
    std::string expiry;
};
inline std::string fixed(int64_t n){
    require(n>0,"positive fixed quantity");
    auto whole=n/100000000,rem=n%100000000;
    std::string r=std::to_string(whole);
    if(rem){auto f=std::to_string(rem+100000000).substr(1);while(f.back()=='0')f.pop_back();r+="."+f;}
    return r;
}
inline FIX::Message full_new(const FullDraft& x){
    auto d=x.order;
    require(identifier(d.id)&&symbol(d.pair)&&(d.side=="1"||d.side=="2")&&decimal(d.qty)>0&&!d.time.empty(),"order identity");
    require(d.kind=="1"||d.kind=="2"||d.kind=="3"||d.kind=="Q","order kind");
    require(d.kind=="1"?d.price.empty():decimal(d.price)>0,"price");
    require(d.tif.empty()||d.tif=="1"||d.tif=="4"||(d.kind=="2"&&d.tif=="3")||((d.kind=="2"||d.kind=="3")&&d.tif=="6"),"TIF");
    require(d.kind!="Q"||d.tif.empty(),"quote TIF");
    require(d.kind!="1"||d.tif.empty()||d.tif=="4","market TIF");
    require(x.expiry.empty()?(d.tif!="6"):(d.kind=="Q"||d.tif=="6"),"expiry");
    require(d.kind!="Q"||d.slippage.empty(),"quote slippage");
    if(!d.slippage.empty()){auto sl=decimal(d.slippage,1);require(sl>=0&&sl%5==0,"slippage");}
    auto m=message("D");set(m,11,d.id);set(m,55,d.pair);set(m,54,d.side);set(m,40,d.kind);set(m,38,d.qty);set(m,60,d.time);
    if(!d.price.empty())set(m,44,d.price);
    if(!d.slippage.empty())set(m,7011,d.slippage);
    if(!d.tif.empty())set(m,59,d.tif);
    if(!x.expiry.empty())set(m,126,x.expiry);
    return m;
}
inline void change_check(const OrderRow& r,const std::string& id){
    bool pending=r.state==OrderState::Pending&&(r.kind=="2"||r.kind=="3");
    bool quote=r.state==OrderState::Executing&&r.kind=="Q";
    require((pending||quote)&&r.evidence.cumulative==0&&r.evidence.leaves>0,"order not eligible");
    require(identifier(id)&&identifier(r.client)&&identifier(r.evidence.order)&&id!=r.client&&symbol(r.evidence.pair),"order identity");
}
inline FIX::Message full_cancel(const OrderRow& r,const std::string& id){
    change_check(r,id);auto m=message("F");set(m,11,id);set(m,37,r.evidence.order);set(m,41,r.client);set(m,55,r.evidence.pair);return m;
}
inline FIX::Message full_replace(const OrderRow& r,const FullDraft& x){
    const auto& d=x.order;change_check(r,d.id);
    require(d.kind==r.kind&&d.side==r.side&&d.pair==r.evidence.pair&&(d.tif.empty()||d.tif=="4"),"replace scope");
    // The guide permits expiry changes; preserve kind/side conservatively.
    auto validation=x;if(!x.expiry.empty()&&d.kind!="Q"){require(d.tif.empty(),"expiry and FOK");validation.order.tif="6";}
    full_new(validation);
    auto m=message("G");set(m,11,d.id);set(m,37,r.evidence.order);set(m,41,r.client);set(m,55,d.pair);set(m,54,d.side);set(m,40,d.kind);set(m,38,d.qty);set(m,44,d.price);
    if(!d.slippage.empty())set(m,7011,d.slippage);
    if(!d.tif.empty())set(m,59,d.tif);
    if(!x.expiry.empty())set(m,126,x.expiry);
    return m;
}
// Vendor identifies Z as exposure-closing but does not establish exact quantity/side semantics.
// Full-close candidate only: actual broker confirmation is required before transmission.
inline FIX::Message close_candidate(const Exposure& e,const std::string& id,const std::string& time){
    require(symbol(e.pair)&&e.amount!=0&&e.amount!=std::numeric_limits<int64_t>::min()&&identifier(id)&&!time.empty(),"close candidate");
    auto m=message("D");set(m,11,id);set(m,55,e.pair);set(m,40,"Z");set(m,54,e.amount>0?"2":"1");set(m,38,fixed(e.amount>0?e.amount:-e.amount));set(m,60,time);return m;
}
}
