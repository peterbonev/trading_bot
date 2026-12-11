/* Offline geometry probe. Sentinel economics are NEVER for live inference. */
#include "trading_bot/consultant.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
static double mean[2232],scale[2232],w[8][TB_ME_WEIGHTS],cw[TB_TC_WEIGHTS];
static unsigned char obs[19608];
static uint64_t word(const unsigned char *p){uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;}
static uint64_t readu(FILE *f){unsigned char b[8];assert(fread(b,1,8,f)==8);return word(b);}
static double real(uint64_t u){double d;memcpy(&d,&u,8);assert(isfinite(d));return d;}
static void readd(FILE *f,double *v,size_t n){for(size_t i=0;i<n;i++)v[i]=real(readu(f));}
static uint64_t field(unsigned i){return word(obs+8+TB_RATIO_WIRE_BYTES+8*i);}
int main(int argc,char **argv){
 assert(argc==3||argc==4);FILE *f=fopen(argv[1],"rb");assert(f);char magic[8];assert(fread(magic,1,8,f)==8&&!memcmp(magic,"TBDEVME1",8));
 uint64_t gen=readu(f),ef=readu(f),cf=readu(f);assert(!readu(f));tb_me_bank b={.generation=gen,.normalizer={mean,scale,2232,ef,TB_ME_ABI}};
 for(unsigned i=0;i<6;i++)b.required[i]=readu(f);
 readd(f,mean,2232);readd(f,scale,2232);for(unsigned i=0;i<8;i++){readd(f,w[i],TB_ME_WEIGHTS);b.model[i]=(tb_me_model){w[i],TB_ME_WEIGHTS,i,TB_ME_ABI,gen,ef};}readd(f,cw,TB_TC_WEIGHTS);assert(fgetc(f)==EOF&&!ferror(f));fclose(f);
 f=fopen(argv[2],"rb");assert(f&&fread(obs,1,sizeof obs,f)==sizeof obs&&fgetc(f)==EOF&&!ferror(f));fclose(f);assert(!memcmp(obs,"TBADOBS1",8));tb_ratio_packet p;assert(tb_ratio_unpack(obs+8,TB_RATIO_WIRE_BYTES,&p));
 tb_tc_model m={cw,TB_TC_WEIGHTS,gen,cf,TB_TC_ABI};tb_tc_market q={{field(25),real(field(26)),real(field(27))},field(23),field(24),real(field(28)),real(field(29)),real(field(30)),real(field(31))};tb_tc_policy k={field(32),field(33),real(field(34)),real(field(35)),real(field(36)),real(field(37)),real(field(38)),real(field(39)),real(field(40))};
 /* Probe pre-economic geometry without enabling any exported economic rows. */
 size_t off=TB_TC_WEIGHTS-17*TB_TC_OUTPUT;
 for(unsigned i=9;i<11;i++)for(unsigned j=0;j<17;j++)assert(cw[off+17*i+j]==0);
 if(argc==4){f=fopen(argv[3],"rb");assert(f);readd(f,cw+off+17*9,34);assert(fgetc(f)==EOF&&!ferror(f));fclose(f);}
 else{cw[off+17*9+16]=100.;cw[off+17*10+16]=1.;}
 tb_tc_proposal a;tb_tc_trace trace;int ok=tb_tc_propose_trace(&m,&b,&p,&q,&k,&a,&trace);
 printf("%d %u %u %.17g %.17g %.17g %llu %llu %.17g\n",ok,a.action,a.horizon,a.entry,a.sl,a.tp,(unsigned long long)a.deadline_ms,(unsigned long long)a.valid_until_ms,a.net_rr);
 if(argc==4){assert(trace.stage==2);printf("%.17g %.17g\n",trace.logits[9],trace.logits[10]);}return 0;
}
