#include "model_gate.h"
#include <assert.h>
#include <stdio.h>
static unsigned char bytes[A4G_BYTES],digest[32];static a4g_model m;static a4t_tensor t;
static void putd(size_t off,double d){uint64_t u;memcpy(&u,&d,8);a4g_put(bytes+off,u);}
static void hash(void){assert(SHA256(bytes,sizeof bytes,digest));}
static a4g_node node;static int found=1,fail=0;static unsigned deleted=0,commits=0;static a4n_router durable;
static int lookup(void *ctx,const unsigned char fp[32],a4g_node *out){(void)ctx;if(!found||memcmp(fp,node.fp,32))return 0;*out=node;return 1;}
static int commit(void *ctx,const a4n_router *old,const a4n_router *next,const unsigned char fp[32],uint64_t seq,double net,unsigned del){(void)ctx;if(fail)return 0;assert(old->last_close==durable.last_close&&old->losses==durable.losses&&old->halted==durable.halted);if(del){assert(fp&&seq&&net<=0&&!memcmp(fp,node.fp,32));deleted++;found=0;}durable=*next;commits++;return 1;}
int main(void){
 memcpy(bytes,"A4NN0001",8);a4g_put(bytes+8,4);a4g_put(bytes+16,7);a4g_put(bytes+24,60);a4g_put(bytes+32,120);a4g_put(bytes+40,A4N_PARAMS);
 for(unsigned i=0;i<474;i++)putd(48+8*(474+i),1);
 putd(A4G_BYTES-80,4);putd(A4G_BYTES-8,.003);hash();
 assert(a4g_load(bytes,sizeof bytes,digest,4,7,180,&m));
 bytes[60]^=1;assert(!a4g_load(bytes,sizeof bytes,digest,4,7,180,&m)&&!m.ready);bytes[60]^=1;
 assert(!a4g_load(bytes,sizeof bytes,digest,4,8,180,&m));assert(!a4g_load(bytes,sizeof bytes,digest,4,7,120,&m));assert(!a4g_load(bytes,sizeof bytes-1,digest,4,7,180,&m));
 putd(48+8*474,0);hash();assert(!a4g_load(bytes,sizeof bytes,digest,4,7,180,&m));putd(48+8*474,1);hash();assert(a4g_load(bytes,sizeof bytes,digest,4,7,180,&m));
 t.origin=180;unsigned n=0;for(unsigned f=0;f<5;f++)for(unsigned j=0;j<60/a4t_minutes[f];j++){t.mask[f][j]=1;for(unsigned k=0;k<6;k++)t.v[f][j][k]=n++;}
 double raw[474];assert(a4g_flat(&t,raw));for(unsigned i=0;i<474;i++)assert(raw[i]==i);
 t.v[4][1][0]=1;assert(!a4g_flat(&t,raw));t.v[4][1][0]=0;assert(a4g_flat(&t,raw));
 a4n_key k={0,2,0,15,1};assert(a4g_fingerprint(k,raw,node.fp));unsigned char other[32];raw[0]=2;assert(a4g_fingerprint(k,raw,other)&&memcmp(other,node.fp,32));
 node.e=(a4n_evidence){k,150,30,1,.9,.001};a4n_router r={0};assert(a4g_route(&r,&m,k,&t,30,.35,lookup,NULL)==A4N_ACCEPT);assert(a4g_route(&r,&m,k,&t,29,.35,lookup,NULL)==A4N_REJECT);
 assert(a4g_settle(&r,1,-1,node.fp,commit,NULL)==A4N_REJECT&&deleted==1&&r.losses==1);assert(a4g_route(&r,&m,k,&t,30,.1,lookup,NULL)==A4N_REJECT);
 assert(a4g_settle(&r,1,-1,node.fp,commit,NULL)==A4N_REJECT&&commits==1);assert(a4g_settle(&r,2,0,node.fp,commit,NULL)==A4N_REJECT);assert(a4g_settle(&r,3,-1,node.fp,commit,NULL)==A4N_FLATTEN&&durable.halted&&deleted==3);
 r=durable;assert(a4g_route(&r,&m,k,&t,30,.1,lookup,NULL)==A4N_FLATTEN);
 r=(a4n_router){0};durable=r;assert(a4g_settle(&r,2,1,node.fp,commit,NULL)==A4N_FLATTEN&&durable.halted);
 r=(a4n_router){0};durable=r;fail=1;assert(a4g_settle(&r,1,1,node.fp,commit,NULL)==A4N_FLATTEN&&r.halted&&!durable.halted);
 puts("A4.13A.156 PASS: model digest/cutoff, canonical flatten, HF-X lookup/invalidation, settlement fail-closed");
}
