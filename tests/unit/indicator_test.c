#include "trading_bot/indicators.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
static tb_indicator_book b;
int main(void){
 tb_indicators s;assert(!tb_indicator_snapshot(&b,0,&s));
 for(uint64_t t=1;t<=48000;t++){double c=100+.001*(double)t;assert(tb_indicator_push(&b,(tb_bar){t,c-.0005,c+.002,c-.002,c},t));}
 for(unsigned f=0;f<TB_FRAMES;f++){assert(tb_indicator_snapshot(&b,f,&s));assert(s.count==48000/tb_frame_minutes[f]&&s.consecutive==s.count&&s.ma_mask==15&&s.pivot_valid&&s.regime==1&&s.di==1);assert(fabs(s.rsi-100)<1e-10&&fabs(s.adx-100)<1e-10);for(unsigned j=0;j<4;j++){unsigned n=(unsigned[]){25,50,100,200}[j];assert(fabs(s.ma[j]-(148-.001*tb_frame_minutes[f]*(n-1)/2))<1e-10);}}
 assert(!tb_indicator_push(&b,(tb_bar){48000,1,1,1,1},48000));assert(!tb_indicator_push(&b,(tb_bar){48001,1,1,1,1},48000));assert(!tb_indicator_push(&b,(tb_bar){48001,1,1,2,1},48001));assert(b.last==48000);
 assert(tb_indicator_push(&b,(tb_bar){48002,148,149,147,148},48002));assert(tb_indicator_snapshot(&b,0,&s)&&s.consecutive==1&&s.ma_mask==0&&isnan(s.momentum[0])&&(s.patterns&TB_DOJI));assert(!tb_indicator_snapshot(&b,5,&s));
 for(uint64_t t=48003;t<=48010;t++){assert(tb_indicator_push(&b,(tb_bar){t,148,149,147,148},t));}assert(tb_indicator_snapshot(&b,1,&s)&&s.count==9601&&s.consecutive==1);assert(s.ma_mask==0);
 b=(tb_indicator_book){0};assert(tb_indicator_push(&b,(tb_bar){1,10,10.5,8,8.5},1));assert(tb_indicator_push(&b,(tb_bar){2,8,11,7.5,10.5},2));assert(tb_indicator_snapshot(&b,0,&s)&&(s.patterns&TB_BULL_ENGULF));assert(tb_indicator_push(&b,(tb_bar){4,11,11.5,7,7.5},4));assert(tb_indicator_snapshot(&b,0,&s)&&!(s.patterns&TB_BEAR_ENGULF));
 b=(tb_indicator_book){0};unsigned down=0,up=0;for(uint64_t t=1;t<=800;t++){double c=t<=250?100+.01*t:t<=500?102.5-.02*(t-250):97.5+.03*(t-500);assert(tb_indicator_push(&b,(tb_bar){t,c-.005,c+.02,c-.02,c},t));assert(tb_indicator_snapshot(&b,0,&s));down|=s.ma_cross_down;up|=s.ma_cross_up;}assert(down==63&&up==63&&(s.patterns&TB_FOUR_UP));
 puts("A166 indicator contracts PASS");return 0;
}
