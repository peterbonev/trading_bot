#define _POSIX_C_SOURCE 200809L
#include "model_bank.h"
#include <openssl/evp.h>
#include <pthread.h>
#include <stdlib.h>
typedef struct {uint64_t generation,qualified_end;size_t refs;a4g_model models[A4N_EXPERTS];} bank;
struct tb_mb {pthread_mutex_t lock;unsigned char pub[32];uint64_t floor;bank *active;};
tb_mb *tb_mb_create(const unsigned char pub[32],uint64_t floor){
 if(!pub||!floor)return NULL;
 tb_mb *b=calloc(1,sizeof *b);if(!b)return NULL;
 if(pthread_mutex_init(&b->lock,NULL)){free(b);return NULL;}
 memcpy(b->pub,pub,32);b->floor=floor;return b;
}
void tb_mb_destroy(tb_mb *b){if(b){free(b->active);pthread_mutex_destroy(&b->lock);free(b);}}
int tb_mb_manifest(uint64_t gen,uint64_t qualified,const unsigned char digests[A4N_EXPERTS][32],unsigned char out[TB_MB_MANIFEST_BYTES]){
 if(!out||!digests||!gen||!qualified)return 0;
 memcpy(out,"A4BANK01",8);a4g_put(out+8,gen);a4g_put(out+16,qualified);memcpy(out+24,digests,32*A4N_EXPERTS);return 1;
}
static int verify(const tb_mb *b,const unsigned char *m,const unsigned char *sig){
 EVP_PKEY *k=EVP_PKEY_new_raw_public_key(EVP_PKEY_ED25519,NULL,b->pub,32);EVP_MD_CTX *c=EVP_MD_CTX_new();
 int ok=k&&c&&EVP_DigestVerifyInit(c,NULL,NULL,NULL,k)==1&&EVP_DigestVerify(c,sig,64,m,TB_MB_MANIFEST_BYTES)==1;
 EVP_MD_CTX_free(c);EVP_PKEY_free(k);return ok;
}
int tb_mb_publish(tb_mb *b,const unsigned char m[TB_MB_MANIFEST_BYTES],const unsigned char sig[64],const tb_mb_blob blobs[A4N_EXPERTS],uint64_t origin){
 if(!b||!m||!sig||!blobs||!origin||origin%60||memcmp(m,"A4BANK01",8))return 0;
 uint64_t gen=a4g_u64(m+8),qualified=a4g_u64(m+16);
 if(!gen||gen<b->floor||!qualified||qualified>=origin||!verify(b,m,sig))return 0;
 bank *next=malloc(sizeof *next);if(!next)return 0;next->generation=gen;next->qualified_end=qualified;next->refs=1;
 for(unsigned i=0;i<A4N_EXPERTS;i++)if(!a4g_load(blobs[i].data,blobs[i].size,m+24+32*i,i,gen,origin,next->models+i)||next->models[i].qualified_end!=qualified){free(next);return 0;}
 if(pthread_mutex_lock(&b->lock)){free(next);return 0;}
 if(b->active&&gen<=b->active->generation){pthread_mutex_unlock(&b->lock);free(next);return 0;}
 bank *old=b->active;b->active=next;int dispose=old&&!--old->refs;pthread_mutex_unlock(&b->lock);if(dispose)free(old);return 1;
}
int tb_mb_read(tb_mb *b,uint64_t origin,tb_mb_visit visit,void *ctx){
 if(!b||!visit||!origin||origin%60||pthread_mutex_lock(&b->lock))return 0;
 bank *p=b->active;if(!p||p->qualified_end>=origin||p->refs==SIZE_MAX){pthread_mutex_unlock(&b->lock);return 0;}
 p->refs++;pthread_mutex_unlock(&b->lock);
 int ok=visit(ctx,p->generation,p->models)==1;
 pthread_mutex_lock(&b->lock);int dispose=!--p->refs;pthread_mutex_unlock(&b->lock);if(dispose)free(p);return ok;
}
