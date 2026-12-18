/* Offline dynamic-calendar TBQSEQ01 -> native M1 parity driver. */
#include "trading_bot/quote_stream.h"
#include <stdlib.h>
#include <string.h>
static int read_u(FILE *f,uint64_t *v){
 unsigned char b[8]; if(fread(b,1,8,f)!=8)return 0;
 *v=0; for(unsigned i=0;i<8;i++)*v|=(uint64_t)b[i]<<(8*i); return 1;
}
static int put_u(uint64_t v){
 unsigned char b[8]; for(unsigned i=0;i<8;i++)b[i]=(unsigned char)(v>>(8*i));
 return fwrite(b,1,8,stdout)==8;
}
static int put_d(double d){uint64_t v;memcpy(&v,&d,8);return put_u(v);}
static int bar(tb_bar b){return put_u(b.t)&&put_d(b.o)&&put_d(b.h)&&put_d(b.l)&&put_d(b.c);}
int main(int argc,char **argv){
 if(argc!=3||strlen(argv[2])!=1||argv[2][0]<'0'||argv[2][0]>'2')return 2;
 FILE *f=fopen(argv[1],"rb"); if(!f)return 2;
 uint64_t start,end,n; tb_open_interval *sessions=NULL; int rc=3;
 if(!read_u(f,&start)||!read_u(f,&end)||!read_u(f,&n)||!n||n>1000000)goto done;
 sessions=calloc((size_t)n,sizeof *sessions); if(!sessions)goto done;
 for(size_t i=0;i<(size_t)n;i++)if(!read_u(f,&sessions[i].start)||!read_u(f,&sessions[i].end))goto done;
 if(fgetc(f)!=EOF||ferror(f))goto done;
 tb_qseq_reader r;tb_tick_m1 s;tb_qseq_row q;tb_bar b;int status;
 if(!tb_qseq_open(&r,stdin)||!tb_tick_m1_init(&s,sessions,(size_t)n,start,end,(unsigned)(argv[2][0]-'0')))goto done;
 while((status=tb_qseq_next(&r,&q))==TB_QSEQ_ROW){
  int x=tb_tick_m1_push(&s,&q,&b);
  if(x==TB_M1_ERROR||(x==TB_M1_BAR&&(b.t>q.quote.timestamp_ms/60000||!bar(b))))goto done;
 }
 if(status!=TB_QSEQ_END||tb_tick_m1_finish(&s,end,&b)!=TB_M1_BAR||!bar(b)||fflush(stdout))goto done;
 rc=0;
 done: free(sessions);fclose(f);return rc;
}
