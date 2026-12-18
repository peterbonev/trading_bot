/* Offline fixture only: never link into production. */
#include "trading_bot/position_consultant.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
static double mean[2232],scale[2232],w[8][TB_ME_WEIGHTS],pw[TB_PC_WEIGHTS];
static unsigned char obs[19608];
static uint64_t word(const unsigned char *p){uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;}
static uint64_t readu(FILE *f){unsigned char b[8];assert(fread(b,1,8,f)==8);return word(b);}
static double real(uint64_t u){double d;memcpy(&d,&u,8);assert(isfinite(d));return d;}
static void readd(FILE *f,double *v,size_t n){for(size_t i=0;i<n;i++)v[i]=real(readu(f));}
static uint64_t field(unsigned i){return word(obs+8+TB_RATIO_WIRE_BYTES+8*i);}
int main(int argc,char **argv){
 assert(argc==4);FILE *f=fopen(argv[1],"rb");assert(f);char magic[8];assert(fread(magic,1,8,f)==8&&!memcmp(magic,"TBDEVPC1",8));
 uint64_t gen=readu(f),ef=readu(f),pf=readu(f);tb_me_bank b={.generation=gen,.normalizer={mean,scale,2232,ef,TB_ME_ABI}};
 for(unsigned i=0;i<6;i++)b.required[i]=readu(f);
 double confidence=real(readu(f));readd(f,mean,2232);readd(f,scale,2232);for(unsigned i=0;i<8;i++){readd(f,w[i],TB_ME_WEIGHTS);b.model[i]=(tb_me_model){w[i],TB_ME_WEIGHTS,i,TB_ME_ABI,gen,ef};}readd(f,pw,TB_PC_WEIGHTS);assert(fgetc(f)==EOF&&!ferror(f));fclose(f);
 f=fopen(argv[2],"rb");assert(f&&fread(obs,1,sizeof obs,f)==sizeof obs&&fgetc(f)==EOF&&!ferror(f));fclose(f);assert(!memcmp(obs,"TBADOBS1",8));tb_ratio_packet r;assert(tb_ratio_unpack(obs+8,TB_RATIO_WIRE_BYTES,&r));
 f=fopen(argv[3],"rb");assert(f);tb_pc_position p={0};p.id=readu(f);p.revision=readu(f);p.opened_ms=readu(f);p.deadline_ms=readu(f);p.asof_ms=readu(f);uint64_t side=readu(f);assert(side==1||side==UINT64_MAX);p.side=side==1?1:-1;p.protected_ack=1;p.entry=real(readu(f));p.sl=real(readu(f));p.tp=real(readu(f));double v[5];readd(f,v,5);assert(fgetc(f)==EOF&&!ferror(f));fclose(f);
 tb_pc_model m={pw,TB_PC_WEIGHTS,gen,pf,TB_PC_ABI};tb_pc_market q={{field(25),real(field(26)),real(field(27))},field(23),r.origin,0,v[0],v[1],real(field(28)),real(field(29)),real(field(30)),real(field(31))};tb_pc_policy k={field(32),field(32),field(33),confidence,v[2],v[3],v[4]};tb_pc_decision o;
 assert(tb_pc_consult(&m,&b,&r,&p,&q,&k,&o));printf("%u %.17g %.17g\n",o.action,o.sl,o.tp);return 0;
}
