#include "trading_bot/quote_stream.h"
#include "trading_bot/calendar_observation.h"
#include <stdio.h>
#include <string.h>
static const tb_open_interval sessions[]={{24000,31200},{34080,41280},{44160,44404}};
static const uint64_t probes[]={31200,41280,44400,44401,44403,44404};
static tb_cal_observer observer;
static tb_cal_packet packet;
static unsigned char wire[TB_CAL_RATIO_BYTES];
static size_t index_probe;
static int put(uint64_t x){
 unsigned char b[8];for(unsigned i=0;i<8;i++)b[i]=(unsigned char)(x>>(8*i));
 return fwrite(b,1,8,stdout)==8;
}
static uint64_t get(const unsigned char *b){
 uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)b[i]<<(8*i);return x;
}
static double real(const unsigned char *b){
 uint64_t u=get(b);double d;memcpy(&d,&u,8);return d;
}
static int push(tb_bar b){
 if(!tb_cal_observer_push(&observer,b,b.t))return 0;
 if(index_probe<sizeof probes/sizeof probes[0]&&b.t>probes[index_probe])return 0;
 if(index_probe<sizeof probes/sizeof probes[0]&&b.t==probes[index_probe]){
  unsigned ready=(unsigned)tb_cal_observer_packet(&observer,50,&packet);
  if(!put(b.t)||fputc((int)ready,stdout)==EOF)return 0;
  if(ready&&(!tb_cal_pack(&packet,wire,sizeof wire)||fwrite(wire,1,sizeof wire,stdout)!=sizeof wire))return 0;
  index_probe++;
 }
 return 1;
}
static int from_bars(void){
 unsigned char b[40];size_t n;
 while((n=fread(b,1,sizeof b,stdin))==sizeof b){
  tb_bar x={get(b),real(b+8),real(b+16),real(b+24),real(b+32)};
  if(!push(x))return 0;
 }
 return n==0&&feof(stdin)&&!ferror(stdin);
}
static int from_ticks(unsigned basis){
 tb_qseq_reader reader;tb_tick_m1 bars;
 if(!tb_qseq_open(&reader,stdin)||!tb_tick_m1_init(&bars,sessions,3,24000,44404,basis))return 0;
 tb_qseq_row row;tb_bar b;int rc;
 while((rc=tb_qseq_next(&reader,&row))==TB_QSEQ_ROW){
  int x=tb_tick_m1_push(&bars,&row,&b);
  if(x==TB_M1_ERROR||(x==TB_M1_BAR&&(b.t>row.quote.timestamp_ms/60000||!push(b))))return 0;
 }
 return rc==TB_QSEQ_END&&tb_tick_m1_finish(&bars,44404,&b)==TB_M1_BAR&&push(b);
}
int main(int argc,char **argv){
 if(argc!=2||!tb_cal_observer_init(&observer,sessions,3,24000,44404,17))return 2;
 int ok;
 if(!strcmp(argv[1],"bars"))ok=from_bars();
 else if(strlen(argv[1])==1&&argv[1][0]>='0'&&argv[1][0]<='2')ok=from_ticks((unsigned)(argv[1][0]-'0'));
 else return 2;
 return ok&&index_probe==sizeof probes/sizeof probes[0]&&!fflush(stdout)?0:3;
}
