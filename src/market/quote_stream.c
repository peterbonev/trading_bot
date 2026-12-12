#include "trading_bot/quote_stream.h"
#include <float.h>
#include <string.h>
_Static_assert(sizeof(double)==8&&DBL_MANT_DIG==53&&DBL_MAX_EXP==1024,"binary64 required");
static uint64_t le(const unsigned char *p){uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;}
static double real(const unsigned char *p){uint64_t x=le(p);double d;memcpy(&d,&x,8);return d;}
int tb_qseq_open(tb_qseq_reader *s,FILE *file){
 unsigned char magic[8];
 if(!s||!file)return 0;
 *s=(tb_qseq_reader){0};
 if(fread(magic,1,sizeof magic,file)!=sizeof magic||memcmp(magic,"TBQSEQ01",8)||ferror(file)){s->failed=1;return 0;}
 s->file=file;s->ready=1;return 1;
}
int tb_qseq_next(tb_qseq_reader *s,tb_qseq_row *out){
 if(!s||!out||!s->ready||s->failed)return TB_QSEQ_ERROR;
 if(s->ended)return TB_QSEQ_END;
 unsigned char raw[TB_QSEQ_RECORD_BYTES];size_t n=fread(raw,1,sizeof raw,s->file);
 if(n==0&&feof(s->file)&&!ferror(s->file)&&s->sequence){s->ended=1;return TB_QSEQ_END;}
 if(n!=sizeof raw||ferror(s->file)){s->failed=1;return TB_QSEQ_ERROR;}
 tb_qseq_row z={.sequence=le(raw),.quote={le(raw+8),real(raw+16),real(raw+24)}};
 if(s->sequence==UINT64_MAX||z.sequence!=s->sequence+1||!tb_quote_valid(&z.quote)||z.quote.timestamp_ms<s->last_ms){s->failed=1;return TB_QSEQ_ERROR;}
 s->sequence=z.sequence;s->last_ms=z.quote.timestamp_ms;*out=z;return TB_QSEQ_ROW;
}
int tb_tick_m1_init(tb_tick_m1 *s,const tb_open_interval *sessions,size_t n,uint64_t start,uint64_t end,unsigned basis){
 if(!s||!sessions||!n||start>=end||end>UINT64_MAX/60000||basis>TB_QSEQ_MID)return 0;
 uint64_t last=0;
 for(size_t i=0;i<n;i++){if(sessions[i].start>=sessions[i].end||sessions[i].start<last||sessions[i].end>UINT64_MAX/60000)return 0;last=sessions[i].end;}
 *s=(tb_tick_m1){.sessions=sessions,.n=n,.start=start,.end=end,.basis=basis,.ready=1};return 1;
}
int tb_tick_m1_push(tb_tick_m1 *s,const tb_qseq_row *row,tb_bar *out){
 if(!s||!row||!out||!s->ready||s->ended||!tb_quote_valid(&row->quote)||!row->sequence||s->sequence==UINT64_MAX||(s->sequence&&row->sequence!=s->sequence+1)||row->quote.timestamp_ms<s->last_ms)return TB_M1_ERROR;
 uint64_t minute=row->quote.timestamp_ms/60000;
 if(minute<s->start||minute>=s->end)return TB_M1_ERROR;
 size_t i=s->index;while(i<s->n&&s->sessions[i].end<=minute)i++;
 if(i==s->n||minute<s->sessions[i].start)return TB_M1_ERROR;
 double p=s->basis==TB_QSEQ_BID?row->quote.bid:s->basis==TB_QSEQ_ASK?row->quote.ask:row->quote.bid+(row->quote.ask-row->quote.bid)*.5;
 int status=TB_M1_BUFFERED;
 if(!s->active||s->current.t!=minute+1){
  if(s->active){*out=s->current;status=TB_M1_BAR;}
  s->current=(tb_bar){minute+1,p,p,p,p};s->active=1;
 }else{
  if(p>s->current.h)s->current.h=p;
  if(p<s->current.l)s->current.l=p;
  s->current.c=p;
 }
 s->index=i;s->sequence=row->sequence;s->last_ms=row->quote.timestamp_ms;return status;
}
int tb_tick_m1_finish(tb_tick_m1 *s,uint64_t watermark,tb_bar *out){
 if(!s||!out||!s->ready||s->ended||watermark!=s->end||!s->active)return TB_M1_ERROR;
 *out=s->current;s->ended=1;s->active=0;return TB_M1_BAR;
}
