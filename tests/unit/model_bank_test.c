#define _POSIX_C_SOURCE 200809L
#include "model_bank.h"
#include <openssl/evp.h>
#include <pthread.h>
#include <stdatomic.h>
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
static unsigned char bytes[24][A4G_BYTES],digests[24][32],manifest[TB_MB_MANIFEST_BYTES],sig[64],pub[32];
static tb_mb_blob blobs[24];static EVP_PKEY *key;static tb_mb *b;static atomic_uint stop,reads;
static void putd(unsigned char *p,double d){uint64_t u;memcpy(&u,&d,8);a4g_put(p,u);}
static void sign_manifest(uint64_t gen,uint64_t q){assert(tb_mb_manifest(gen,q,(const unsigned char (*)[32])digests,manifest));EVP_MD_CTX *c=EVP_MD_CTX_new();size_t n=64;assert(c&&EVP_DigestSignInit(c,NULL,NULL,NULL,key)==1&&EVP_DigestSign(c,sig,&n,manifest,sizeof manifest)==1&&n==64);EVP_MD_CTX_free(c);}
static void build(uint64_t gen,uint64_t q){for(unsigned i=0;i<24;i++){unsigned char *p=bytes[i];memset(p,0,A4G_BYTES);memcpy(p,"A4NN0001",8);a4g_put(p+8,i);a4g_put(p+16,gen);a4g_put(p+24,60);a4g_put(p+32,q);a4g_put(p+40,A4N_PARAMS);for(unsigned j=0;j<474;j++)putd(p+48+8*(474+j),1);putd(p+A4G_BYTES-8,(double)gen/1000);assert(SHA256(p,A4G_BYTES,digests[i]));blobs[i]=(tb_mb_blob){p,A4G_BYTES};}sign_manifest(gen,q);}
static int check(void *ctx,uint64_t gen,const a4g_model m[24]){uint64_t *expected=ctx;if(expected&&gen!=*expected)return 0;for(unsigned i=0;i<24;i++){assert(m[i].id==i&&m[i].generation==gen&&m[i].ready==1&&m[i].w[A4N_PARAMS-1]==(double)gen/1000);a4n_key k={i/6,(i/2)%3,i%2,5,1};double f[474]={0};a4n_prediction p;a4n_model n={m[i].w,A4N_PARAMS,i,m[i].fit_end,1};assert(a4n_infer(&n,k,600,f,474,&p)&&p.p==.5&&p.net==(double)gen/1000);}return 1;}
static int publish_during_lease(void *ctx,uint64_t gen,const a4g_model m[24]){(void)ctx;assert(gen==8);assert(tb_mb_publish(b,manifest,sig,blobs,240));return check(&gen,gen,m);}
static void *reader(void *unused){(void)unused;do{assert(tb_mb_read(b,600,check,NULL));atomic_fetch_add(&reads,1);}while(!atomic_load(&stop));return NULL;}
int main(void){unsigned char priv[32]={7};size_t n=32;key=EVP_PKEY_new_raw_private_key(EVP_PKEY_ED25519,NULL,priv,32);assert(key&&EVP_PKEY_get_raw_public_key(key,pub,&n)==1&&n==32);b=tb_mb_create(pub,2);assert(b&&!tb_mb_read(b,600,check,NULL));
 build(1,120);assert(!tb_mb_publish(b,manifest,sig,blobs,240));build(2,120);assert(tb_mb_publish(b,manifest,sig,blobs,240));uint64_t expected=2;assert(tb_mb_read(b,240,check,&expected)&&!tb_mb_read(b,120,check,NULL));assert(!tb_mb_publish(b,manifest,sig,blobs,240));
 build(3,180);sig[0]^=1;assert(!tb_mb_publish(b,manifest,sig,blobs,240));sig[0]^=1;blobs[23].size--;assert(!tb_mb_publish(b,manifest,sig,blobs,240));blobs[23].size++;bytes[23][100]^=1;assert(!tb_mb_publish(b,manifest,sig,blobs,240));bytes[23][100]^=1;
 /* Even a valid signature cannot authorize wrong ABI, ID, cutoff or NaN. */
 memcpy(bytes[23],"A4NNDV01",8);assert(SHA256(bytes[23],A4G_BYTES,digests[23]));sign_manifest(3,180);assert(!tb_mb_publish(b,manifest,sig,blobs,240));build(3,180);a4g_put(bytes[23]+8,22);assert(SHA256(bytes[23],A4G_BYTES,digests[23]));sign_manifest(3,180);assert(!tb_mb_publish(b,manifest,sig,blobs,240));build(3,180);a4g_put(bytes[23]+32,120);assert(SHA256(bytes[23],A4G_BYTES,digests[23]));sign_manifest(3,180);assert(!tb_mb_publish(b,manifest,sig,blobs,240));build(3,180);putd(bytes[23]+48,NAN);assert(SHA256(bytes[23],A4G_BYTES,digests[23]));sign_manifest(3,180);assert(!tb_mb_publish(b,manifest,sig,blobs,240));assert(tb_mb_read(b,240,check,&expected));
 pthread_t threads[4];for(unsigned i=0;i<4;i++)assert(!pthread_create(threads+i,NULL,reader,NULL));for(uint64_t gen=3;gen<=8;gen++){build(gen,180);assert(tb_mb_publish(b,manifest,sig,blobs,240));}atomic_store(&stop,1);for(unsigned i=0;i<4;i++)assert(!pthread_join(threads[i],NULL));expected=8;assert(tb_mb_read(b,600,check,&expected)&&atomic_load(&reads)>=4);build(7,180);assert(!tb_mb_publish(b,manifest,sig,blobs,240));build(9,180);assert(tb_mb_read(b,600,publish_during_lease,NULL));expected=9;assert(tb_mb_read(b,600,check,&expected));tb_mb_destroy(b);
 /* Fresh process relies on external floor, not the old in-memory bank. */
 b=tb_mb_create(pub,9);build(8,180);assert(b&&!tb_mb_publish(b,manifest,sig,blobs,240));build(9,180);assert(tb_mb_publish(b,manifest,sig,blobs,240));tb_mb_destroy(b);EVP_PKEY_free(key);printf("A169A PASS: 24-expert signed publication, invalid bank rejection, %u concurrent consistent reads, generation floor\n",atomic_load(&reads));return 0;}
