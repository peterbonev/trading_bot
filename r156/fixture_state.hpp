// TEST ONLY: minimal structural declarations; no protocol or broker behavior.
#pragma once
#include <algorithm>
#include <cstdint>
#include <limits>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>
namespace dukafix {
inline void require(bool yes,const char* why){if(!yes)throw std::runtime_error(why);}
struct Level {int64_t price,size;std::string time;};
struct Book {std::string pair,request;std::vector<Level> bids,asks;int64_t sequence;std::string sending_time;};
struct Account {std::string currency;int64_t equity,margin,leverage;};
struct Exposure {std::string pair;int64_t amount,price;};
struct OrderEvidence {std::string order,execution,pair,status,exec_type;int64_t cumulative,leaves,average;};
enum class OrderState { Pending, Executing, Partial, Filled, Canceled, Rejected, RetryUnknown, Unknown };
struct OrderRow {OrderEvidence evidence;std::string side,client,kind;OrderState state;};
struct FeedRow {Book book;int64_t received_ms;};
struct SessionView {uint64_t generation=0;bool online=false,hold=false;int64_t seq=0;};
struct View {
    SessionView feed,trade;
    std::map<std::string,std::string> instruments;
    std::map<std::string,FeedRow> books;
    std::map<std::string,Exposure> exposures;
    std::map<std::string,OrderRow> orders;
    bool account_seen=false;
    int64_t account_received_ms=-1;
    Account account_data{};
    bool reconciled=false,execution_enabled=false;
};
}
