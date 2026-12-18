#include "trading_bot/quote_stream.h"
#include <stdlib.h>
#include <string.h>
static int u(uint64_t x){unsigned char p[8];for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(x>>(8*i));return fwrite(p,1,8,stdout)==8;}
static int d(double x){uint64_t y;memcpy(&y,&x,8);return u(y);}
static int bar(tb_bar b){return u(b.t)&&d(b.o)&&d(b.h)&&d(b.l)&&d(b.c);}
int main(int argc,char **argv){
 if(argc!=2||strlen(argv[1])!=1||argv[1][0]<'0'||argv[1][0]>'2')return 2;
 unsigned basis=(unsigned)(argv[1][0]-'0');tb_open_interval sessions[]={{100,160},{180,240}};
 tb_qseq_reader r;tb_tick_m1 s;if(!tb_qseq_open(&r,stdin)||!tb_tick_m1_init(&s,sessions,2,100,240,basis))return 3;
 tb_qseq_row q;tb_bar b;int status;
 while((status=tb_qseq_next(&r,&q))==TB_QSEQ_ROW){
  int x=tb_tick_m1_push(&s,&q,&b);if(x==TB_M1_ERROR||(x==TB_M1_BAR&&!bar(b)))return 4;
 }
 if(status!=TB_QSEQ_END||tb_tick_m1_finish(&s,240,&b)!=TB_M1_BAR||!bar(b)||fflush(stdout))return 5;
 return 0;
}
