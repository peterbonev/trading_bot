#include "trading_bot/behavior_replay_receipt_v2.h"
#include <assert.h>
#include <math.h>
#include <string.h>
#include <stdio.h>
static tb_cal_observer observer;
static tb_mb_lifecycle initial;
static tb_mb_pair pair;
static const uint64_t origin=38400,start=24000,end=40000;
static double price(uint64_t t){return 100+.01*(double)((int)(t%2)*2-1);}
static void push(uint64_t t){double x=price(t);assert(tb_cal_observer_push(&observer,(tb_bar){t,x,x+.05,x-.05,x},t));}
static void setup(unsigned side){
 static const tb_open_interval session={24000,40000};
 assert(tb_cal_observer_init(&observer,&session,1,start,end,7));
 for(uint64_t t=start+1;t<=origin;t++)push(t);
 tb_mb_forecast f={.capture_id=3,.source_id=1,.instrument_id=2,.generation=1,.fit_end=38000,.origin=origin,.created_ms=origin*60000,.horizon=15,.ratio_version=2,.calendar_id=7,.reference=price(origin),.entry_digest={1}};
 for(unsigned j=0;j<2;j++){
  f.knot[j].wall_minutes=f.knot[j].trading_minutes=j?15:5;
  f.knot[j].price=side==1?(tb_mb_interval){100,110,120}:(tb_mb_interval){-120,-110,-100};
  for(unsigned i=0;i<6;i++){f.knot[j].mask[i]=UINT64_C(1)<<TB_R_ATR;f.knot[j].ratio[i][TB_R_ATR]=(tb_mb_interval){1,2,3};}
 }
 tb_mb_binding b={4,5,1,origin*60000+100,(origin+15)*60000,side,100,side==1?99:101,side==1?101:99};
 initial=(tb_mb_lifecycle){0};assert(tb_mb_seal(&f,&b,&initial.benchmark));assert(tb_mb_replay_start(&initial.benchmark,&observer,&initial.clock));
 initial.revision=b.initial_revision;initial.sl=b.sl;initial.tp=b.tp;initial.mode=TB_MB_FIXED;initial.ready=1;initial.last_event=b.opened_ms;
}
static void u(FILE *f,uint64_t x){unsigned char p[8];for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(x>>(8*i));assert(fwrite(p,1,8,f)==8);}
static void d(FILE *f,double x){uint64_t bits;memcpy(&bits,&x,8);u(f,bits);}
static void row(FILE *f,uint64_t seq,uint64_t ms,double bid,double ask){u(f,seq);u(f,ms);d(f,bid);d(f,ask);}
static void run(unsigned side,unsigned bad){
 setup(side);
 FILE *f=tmpfile();assert(f);assert(fwrite("TBQSEQ01",1,8,f)==8);
 uint64_t t=origin*60000;
 row(f,1,t+50,99.999,100.001);
 row(f,2,t+100,side==1?99.998:100,side==1?100:100.002);
 row(f,3,t+100,99.999,100.001); /* strictly after entry by ordinal */
 row(f,4,t+60000,side==1?101:98.998,side==1?101.002:99);
 row(f,5,t+60000,side==1?101.01:98.988,side==1?101.012:98.99);
 if(bad==1)fputc(1,f);
 rewind(f);
 tb_qr_policy k={7,end*60000,60000,.001,.005,2,3,1};
 tb_pc_policy pc={1000,1000,500,.7,10,20,1};
 tb_mb_policy mp={1000,1000,500,10,20,.5,.5,10,1};
 tb_mb_stream_plan plan={origin,origin+2,2,bad==2?6:5,1,2,TB_QSEQ_MID};
 if(bad==3)plan.entry_sequence=1;
 tb_mb_pair_result r;memset(&r,0,sizeof r);r.complete=99;
 int ok=tb_mb_stream_run(f,&plan,&observer,&initial,&k,2,TB_QR_ACCEPT,50,&mp,0,0,&pc,&pair,&r);
 if(bad){assert(!ok&&r.complete==99&&!pair.ready);}
 else{
  assert(ok&&r.complete&&observer.calendar.book.last==origin+2);
  for(unsigned i=0;i<TB_MB_ARMS;i++){
   assert(r.result[i].reason==TB_QR_TARGET&&r.result[i].close_ms==t+60000);
   assert(pair.arm[i].execution.last_sequence==4&&r.delta_bps[i]==0);
   assert(pair.arm[i].settled&&!pair.arm[i].settlement.native_eligible);
  }
 }
 fclose(f);
}
static uint64_t read_u64(const unsigned char *p){
 uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;
}
static unsigned hex_digit(char c){
 if(c>='0'&&c<='9')return (unsigned)(c-'0');
 if(c>='a'&&c<='f')return (unsigned)(c-'a'+10);
 return 16;
}
static void read_pin(const char *text,unsigned char out[32]){
 assert(strlen(text)==64);
 for(unsigned i=0;i<32;i++){
  unsigned a=hex_digit(text[2*i]),b=hex_digit(text[2*i+1]);
  assert(a<16&&b<16);out[i]=(unsigned char)(16*a+b);
 }
 assert(tb_mb_receipt_pin(out));
}
static void export_file(FILE *source,const char *path){
 unsigned char buf[8192];size_t n;
 assert(fseek(source,0,SEEK_SET)==0);
 FILE *out=fopen(path,"wbx");assert(out);
 while((n=fread(buf,1,sizeof buf,source))!=0)assert(fwrite(buf,1,n,out)==n);
 assert(!ferror(source));assert(fclose(out)==0);
}
static void receipt_run(unsigned side,unsigned bad,unsigned version,char **export_args){
 setup(side);
 FILE *f=tmpfile(),*sink=tmpfile();assert(f&&sink);
 assert(fwrite("TBQSEQ01",1,8,f)==8);
 uint64_t t=origin*60000;
 row(f,1,t+50,99.999,100.001);
 row(f,2,t+100,side==1?99.998:100,side==1?100:100.002);
 row(f,3,t+100,99.999,100.001);
 row(f,4,t+60000,side==1?101:98.998,side==1?101.002:99);
 row(f,5,t+60000,side==1?101.01:98.988,side==1?101.012:98.99);
 for(unsigned j=2;j<15;j++)row(f,4+j,t+(uint64_t)j*60000,100,100.002);
 if(bad==1)fputc(1,f);
 rewind(f);
 tb_qr_policy k={7,end*60000,60000,.001,.005,2,3,1};
 tb_pc_policy pc={1000,1000,500,.7,10,20,1};
 tb_mb_policy mp={1000,1000,500,10,20,.5,.5,10,1};
 tb_mb_stream_plan plan={origin,origin+15,2,18,1,2,TB_QSEQ_MID};
 tb_mb_receipt_binding binding={.candidate={1},.manifest={2},.config={3},.segment={4},.parent_entry_sequence=1002};
 assert(tb_mb_receipt_hash(f,binding.segment));
 if(export_args){
  assert(side==1&&bad==0&&version==2);
  read_pin(export_args[2],binding.candidate);read_pin(export_args[3],binding.manifest);read_pin(export_args[4],binding.config);
 }
 if(bad==2)binding.parent_entry_sequence=1;
 if(bad==3)binding.candidate[0]=0;
 if(bad==4)binding.segment[0]^=1;
 if(bad==5)binding.parent_entry_sequence=UINT64_MAX;
 int ok=version==2?
  tb_mb_stream_run_receipt_v2(f,&plan,&observer,&initial,&k,2,TB_QR_ACCEPT,50,&mp,0,0,&pc,&pair,&binding,sink):
  tb_mb_stream_run_receipt(f,&plan,&observer,&initial,&k,2,TB_QR_ACCEPT,50,&mp,0,0,&pc,&pair,&binding,sink);
 rewind(sink);
 if(bad){assert(!ok&&fgetc(sink)==EOF);}
 else{
  unsigned char data[TB_MB_RECEIPT_V2_BYTES];
  size_t bytes=version==2?TB_MB_RECEIPT_V2_BYTES:TB_MB_RECEIPT_BYTES;
  assert(ok&&fread(data,1,bytes,sink)==bytes&&fgetc(sink)==EOF);
  assert(!memcmp(data,version==2?"TBMBREC2":"TBMBREC1",8)&&!memcmp(data+8,binding.candidate,32)&&!memcmp(data+40,binding.manifest,32)&&!memcmp(data+72,binding.config,32)&&!memcmp(data+104,binding.segment,32));
  assert(read_u64(data+136)==1002&&read_u64(data+144)==2&&read_u64(data+152)==1&&read_u64(data+160)==2);
  assert(read_u64(data+168)==t+100&&read_u64(data+176)==(origin+15)*60000);
  for(unsigned i=0;i<TB_MB_ARMS;i++){
   const unsigned char *a=data+184+(version==2?72u:32u)*i;
   uint64_t bits=read_u64(a+(version==2?64u:24u));double net;
   memcpy(&net,&bits,8);
   assert(read_u64(a)==TB_QR_CLOSED&&read_u64(a+8)==TB_QR_TARGET&&read_u64(a+16)==t+60000);
   assert(net==pair.arm[i].execution.result.net_bps);
   if(version==2){
    const tb_qr_result *result=&pair.arm[i].execution.result;
    double fill,cost;
    bits=read_u64(a+48);memcpy(&fill,&bits,8);
    bits=read_u64(a+56);memcpy(&cost,&bits,8);
    assert(read_u64(a+24)==4&&read_u64(a+32)==1004);
    assert(read_u64(a+24)==pair.arm[i].execution.last_sequence);
    assert(read_u64(a+40)==result->updates&&fill==result->fill&&cost==result->cost_per_unit);
   }
  }
 }
 if(export_args){export_file(f,export_args[0]);export_file(sink,export_args[1]);}
 fclose(f);fclose(sink);
}
int main(int argc,char **argv){
 if(argc==7&&!strcmp(argv[1],"--export-v2")){
  receipt_run(1,0,2,argv+2);return 0;
 }
 assert(argc==1);
 run(1,0);run(2,0);run(1,1);run(1,2);run(1,3);
 for(unsigned version=1;version<=2;version++){
  receipt_run(1,0,version,NULL);receipt_run(2,0,version,NULL);
  for(unsigned bad=1;bad<=4;bad++)receipt_run(1,bad,version,NULL);
 }
 receipt_run(1,5,2,NULL);
 puts("Native binary stream -> completed M1 -> anchored four-arm replay");
 return 0;
}
