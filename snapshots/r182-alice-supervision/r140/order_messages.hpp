#pragma once
#include "state.hpp"
namespace dukafix {
// Offline wire constructors only; no order transport or execution path.
struct Draft {std::string id,pair,side,kind,qty,price,slippage,time,tif;};
inline void draft_check(const Draft& d){
    require(identifier(d.id)&&symbol(d.pair)&&(d.side=="1"||d.side=="2"),"draft identity");
    require(d.kind=="1"||d.kind=="2"||d.kind=="3","order type unqualified");
    require(decimal(d.qty)>0,"quantity");
    require(d.kind=="1"?d.price.empty():decimal(d.price)>0,"price");
    auto slip=decimal(d.slippage,1);
    require(slip>=0&&slip%5==0,"half pip slippage");
    require(!d.time.empty(),"transaction time");
    require(d.tif.empty()||(d.kind!="1"&&(d.tif=="1"||d.tif=="4"||(d.kind=="2"&&d.tif=="3"))),"time in force");
}
inline FIX::Message draft_new(const Draft& d){
    draft_check(d);auto m=message("D");
    set(m,11,d.id);set(m,55,d.pair);set(m,54,d.side);set(m,40,d.kind);set(m,38,d.qty);set(m,60,d.time);set(m,7011,d.slippage);
    if(!d.price.empty())set(m,44,d.price);
    if(!d.tif.empty())set(m,59,d.tif);
    return m;
}
inline void pending_check(const OrderRow& r,const std::string& id){
    require(r.state==OrderState::Pending&&(r.kind=="2"||r.kind=="3")&&r.evidence.cumulative==0&&r.evidence.leaves>0,"not qualified pending order");
    require(identifier(id)&&identifier(r.client)&&identifier(r.evidence.order)&&id!=r.client&&symbol(r.evidence.pair),"order identity");
}
inline FIX::Message draft_cancel(const OrderRow& r,const std::string& id){
    pending_check(r,id);auto m=message("F");set(m,11,id);set(m,37,r.evidence.order);set(m,41,r.client);set(m,55,r.evidence.pair);return m;
}
inline FIX::Message draft_replace(const OrderRow& r,const Draft& d){
    pending_check(r,d.id);draft_check(d);
    require(d.kind==r.kind&&d.side==r.side&&d.pair==r.evidence.pair&&(d.tif.empty()||d.tif=="4"),"replace scope");
    auto m=message("G");set(m,11,d.id);set(m,37,r.evidence.order);set(m,41,r.client);set(m,55,d.pair);set(m,54,d.side);set(m,40,d.kind);set(m,38,d.qty);set(m,44,d.price);set(m,7011,d.slippage);
    if(!d.tif.empty())set(m,59,d.tif);
    return m;
}
}
