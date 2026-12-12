#include "trading_bot/quote_stream.h"
#include <assert.h>
#include <math.h>
#include <string.h>
static void u(FILE *f,uint64_t x){unsigned char p[8];for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(x>>(8*i));assert(fwrite(p,1,8,f)==8);}
static void d(FILE *f,double x){uint64_t y;memcpy(&y,&x,8);u(f,y);}
static void row(FILE *f,uint64_t i,uint64_t t,double b,double a){u(f,i);u(f,t);d(f,b);d(f,a);}
static FILE *stream(void){FILE *f=tmpfile();assert(f);assert(fwrite("TBQSEQ01",1,8,f)==8);return f;}
static void bad(unsigned type){
 FILE *f=stream();if(type==0)fputc(1,f);else if(type==1)row(f,2,60000,1,2);else if(type==2)row(f,1,60000,2,1);else if(type==3)row(f,1,60000,NAN,2);else if(type==4){row(f,1,60001,1,2);row(f,2,60000,1,2);}
 rewind(f);tb_qseq_reader r;tb_qseq_row q={.sequence=999};assert(tb_qseq_open(&r,f));
 if(type==4)assert(tb_qseq_next(&r,&q)==TB_QSEQ_ROW);
 uint64_t seq=q.sequence;assert(tb_qseq_next(&r,&q)==TB_QSEQ_ERROR&&q.sequence==seq);assert(tb_qseq_next(&r,&q)==TB_QSEQ_ERROR);fclose(f);
}
int main(void){
 for(unsigned i=0;i<6;i++)bad(i);
 FILE *f=stream();row(f,1,6000000,10,12);row(f,2,6000000,12,14);row(f,3,6000010,9,11);row(f,4,6180000,20,22);rewind(f);
 tb_qseq_reader r;assert(tb_qseq_open(&r,f));tb_open_interval cal[]={{100,102},{103,105}};tb_tick_m1 s;assert(tb_tick_m1_init(&s,cal,2,100,105,TB_QSEQ_MID));
 tb_qseq_row q;tb_bar b={0};for(unsigned i=1;i<=4;i++){
  assert(tb_qseq_next(&r,&q)==TB_QSEQ_ROW&&q.sequence==i);
  int status=tb_tick_m1_push(&s,&q,&b);assert(status==(i==4?TB_M1_BAR:TB_M1_BUFFERED));
 }
 assert(b.t==101&&b.o==11&&b.h==13&&b.l==10&&b.c==10);
 assert(tb_qseq_next(&r,&q)==TB_QSEQ_END&&tb_qseq_next(&r,&q)==TB_QSEQ_END);fclose(f);
 assert(tb_tick_m1_finish(&s,104,&b)==TB_M1_ERROR);assert(tb_tick_m1_finish(&s,105,&b)==TB_M1_BAR&&b.t==104&&b.c==21);assert(tb_tick_m1_finish(&s,105,&b)==TB_M1_ERROR);
 assert(tb_tick_m1_init(&s,cal,2,100,105,TB_QSEQ_BID));q=(tb_qseq_row){5,{6000000,10,12}};assert(tb_tick_m1_push(&s,&q,&b)==TB_M1_BUFFERED);
 q.sequence=7;assert(tb_tick_m1_push(&s,&q,&b)==TB_M1_ERROR&&s.sequence==5);q.sequence=6;q.quote.timestamp_ms=6120000;assert(tb_tick_m1_push(&s,&q,&b)==TB_M1_ERROR&&s.sequence==5);
 q.quote.timestamp_ms=6060000;assert(tb_tick_m1_push(&s,&q,&b)==TB_M1_BAR&&b.c==10);
 assert(tb_tick_m1_init(&s,cal,2,100,105,TB_QSEQ_ASK));assert(tb_tick_m1_push(&s,&q,&b)==TB_M1_BUFFERED);assert(tb_tick_m1_finish(&s,105,&b)==TB_M1_BAR&&b.c==12);
 f=tmpfile();assert(f);fputs("BADMAGIC",f);rewind(f);assert(!tb_qseq_open(&r,f));fclose(f);
 puts("TBQSEQ01 reader and tick M1 PASS");return 0;
}
