#include "portfolio_guard.h"
#include <assert.h>
#include <stdio.h>
int main(void){
 a4p_account a={.equity=10000,.free_margin=10000,.asof=240,.session_end=300,.reconciled=1};a4p_policy p={.total_margin_fraction=.35,.total_risk_fraction=.02,.trade_risk_fraction=.01,.score_asof=239};a4p_contract c={1,20,1,1,1,1};a4n_key k={0,2,0,15,1};a4b_plan plan={1,100,99,102,240,1};a4p_order o;
 assert(a4p_size(&a,&p,&c,k,&plan,240,&o)&&o.qty==98&&o.risk<=100&&o.shadow_only&&o.deadline==255);
 p.trade_risk_fraction=.02;assert(a4p_size(&a,&p,&c,k,&plan,240,&o));double base=o.margin;p.score[0]=3;assert(a4p_size(&a,&p,&c,k,&plan,240,&o)&&o.margin>base);
 a.reserved_margin=3499;a.reserved_by_inst[0]=3499;assert(!a4p_size(&a,&p,&c,k,&plan,240,&o));a.reserved_margin=a.reserved_by_inst[0]=0;
 a.session_end=254;assert(!a4p_size(&a,&p,&c,k,&plan,240,&o));a.session_end=300;k.regime=1;assert(!a4p_size(&a,&p,&c,k,&plan,240,&o));k.regime=2;
 c.leverage=21;assert(!a4p_size(&a,&p,&c,k,&plan,240,&o));c.leverage=20;p.score_asof=240;assert(!a4p_size(&a,&p,&c,k,&plan,240,&o));p.score_asof=239;
 a4p_position pos={1,99,102,255,1};assert(a4p_monitor(&pos,241,0,100,100.02,98,104)==A4P_KEEP);assert(a4p_monitor(&pos,241,0,100,100.02,101,104)==A4P_CLOSE);assert(a4p_monitor(&pos,255,0,100,100.02,98,104)==A4P_CLOSE);assert(a4p_monitor(&pos,241,1,100,100.02,98,104)==A4P_CLOSE);
 assert(a4p_pair(&pos,101,101.02,100,103,1)==A4P_UPDATE_PAIR);assert(a4p_pair(&pos,101,101.02,100,102,1)==A4P_KEEP);assert(a4p_pair(&pos,101,101.02,98,103,1)==A4P_KEEP);
 pos=(a4p_position){-1,102,98,255,1};assert(a4p_monitor(&pos,241,0,100,100.02,96,104)==A4P_KEEP);assert(a4p_pair(&pos,99,99.02,101,97,1)==A4P_UPDATE_PAIR);pos.protected_ack=0;assert(a4p_monitor(&pos,241,0,100,100.02,96,104)==A4P_CLOSE);
 puts("A163 PASS: continuous allocation, equity and reservations, broker leverage ceiling, intraday, paired TP/SL and emergency exit");
}
