/* 7k: H1/H4 decision stream; 7o: five-minute offline teacher endpoints. */
#include "trading_bot/quote_stream.h"
#include "trading_bot/calendar_observation.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static tb_cal_observer observer;
static tb_cal_packet packet;
static tb_observer trend_book;
static unsigned char wire[TB_CAL_RATIO_BYTES];
static uint64_t le(const unsigned char *p){uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;}
static double real(const unsigned char *p){uint64_t u=le(p);double d;memcpy(&d,&u,8);return d;}
static int read_u(FILE *f,uint64_t *v){unsigned char p[8];if(fread(p,1,8,f)!=8)return 0;*v=le(p);return 1;}
static int put(uint64_t x){unsigned char p[8];for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(x>>(8*i));return fwrite(p,1,8,stdout)==8;}
static unsigned cadence,minimum;
static uint64_t observed;
static int push(tb_bar b){
 if(!tb_cal_observer_push(&observer,b,b.t))return 0;
 observed++;
 if(b.t%cadence)return 1;
 int ready=tb_cal_observer_packet(&observer,minimum,&packet);
 if(!put(b.t)||fputc(ready,stdout)==EOF)return 0;
 if(!ready)return 1;
 trend_book.indicators=observer.calendar.book;tb_trend_view tr;
 if(!tb_observer_trend(&trend_book,minimum,&tr)||!put(tr.bull)||!put(tr.bear)||!put((uint64_t)(tr.anchor+1))||!put(tr.depth))return 0;
 return tb_cal_pack(&packet,wire,sizeof wire)&&fwrite(wire,1,sizeof wire,stdout)==sizeof wire;
}
int main(int argc,char **argv){
 if(argc!=3)return 2;
 FILE *f=fopen(argv[1],"rb");if(!f)return 2;
 uint64_t start,end,id,n,step,min;tb_open_interval *sessions=NULL;int rc=3;
 if(!read_u(f,&start)||!read_u(f,&end)||!read_u(f,&id)||!read_u(f,&n)||!read_u(f,&step)||!read_u(f,&min)
 ||!start||start>=end||end>UINT64_MAX/60000||end-start>366*1440||!n||n>1000000||!id||(step!=5&&step!=60&&step!=240)||min<50||min>200)goto done;
 cadence=(unsigned)step;minimum=(unsigned)min;
 sessions=calloc((size_t)n,sizeof *sessions);if(!sessions)goto done;
 for(size_t i=0;i<(size_t)n;i++)if(!read_u(f,&sessions[i].start)||!read_u(f,&sessions[i].end))goto done;
 if(fgetc(f)!=EOF||ferror(f)||!tb_cal_observer_init(&observer,sessions,(size_t)n,start,end,id))goto done;
 if(!strcmp(argv[2],"bars")){
  unsigned char b[40];size_t k;
  while((k=fread(b,1,sizeof b,stdin))==sizeof b){
   tb_bar x={le(b),real(b+8),real(b+16),real(b+24),real(b+32)};
   if(!push(x))goto done;
  }
  if(k||!feof(stdin)||ferror(stdin))goto done;
 }else{
  if(strlen(argv[2])!=1||argv[2][0]<'0'||argv[2][0]>'2')goto done;
  tb_qseq_reader reader;tb_tick_m1 agg;tb_qseq_row row;tb_bar b;int status;
  if(!tb_qseq_open(&reader,stdin)||!tb_tick_m1_init(&agg,sessions,(size_t)n,start,end,(unsigned)(argv[2][0]-'0')))goto done;
  while((status=tb_qseq_next(&reader,&row))==TB_QSEQ_ROW){
   int x=tb_tick_m1_push(&agg,&row,&b);
   if(x==TB_M1_ERROR||(x==TB_M1_BAR&&(b.t>row.quote.timestamp_ms/60000||!push(b))))goto done;
  }
  if(status!=TB_QSEQ_END||tb_tick_m1_finish(&agg,end,&b)!=TB_M1_BAR||!push(b))goto done;
 }
 if(!observed||fflush(stdout))goto done;
 rc=0;
 done:free(sessions);fclose(f);return rc;
}
