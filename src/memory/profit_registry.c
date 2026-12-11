#define _POSIX_C_SOURCE 200809L
#include "profit_registry.h"
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/file.h>
#include <errno.h>
struct tb_pr {tb_pl *ledger;tb_pr_row *rows;tb_pr_row **index;size_t n,max_slots;int fd;unsigned blocked;};
static const unsigned start[5]={468,456,432,360,0};
static int cmp(const void *va,const void *vb){const tb_pr_row *a=va,*b=vb;if(a->domain!=b->domain)return a->domain<b->domain?-1:1;if(a->level!=b->level)return a->level<b->level?-1:1;for(unsigned i=start[a->level];i<474;i++)if(a->bins[i]!=b->bins[i])return a->bins[i]<b->bins[i]?-1:1;return 0;}
static int idcmp(const void *a,const void *b){uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;return (x>y)-(x<y);}
int tb_pr_keys(a4n_key k,const a4t_tensor *t,tb_pr_row out[5]){
 if(!out||!a4n_key_ok(k))return 0;
 double raw[474];if(!a4g_flat(t,raw))return 0;
 unsigned h=k.horizon==5?0:k.horizon==15?1:k.horizon==30?2:3;
 uint32_t domain=((a4n_id(k)*4+h)*63+k.action-1)+1;
 tb_pr_row z[5]={{0}};for(unsigned l=0;l<5;l++){z[l].domain=domain;z[l].level=l;for(unsigned i=start[l];i<474;i++){double x=floor(raw[i]/(i%6==5?4.0:2.0));if(!isfinite(x)||x<INT32_MIN||x>INT32_MAX)return 0;z[l].bins[i]=(int32_t)x;}}
 memcpy(out,z,sizeof z);return 1;
}
static int ptrcmp(const void *a,const void *b){return cmp(*(tb_pr_row *const *)a,*(tb_pr_row *const *)b);}
static const tb_pr_row *find(const tb_pr *p,const tb_pr_row *key){
 size_t lo=0,hi=p->n;while(lo<hi){size_t m=lo+(hi-lo)/2;int c=cmp(key,p->index[m]);if(!c)return p->index[m];if(c<0)hi=m;else lo=m+1;}return NULL;
}
static int validate(const tb_pr_row *a,size_t n){
 if(!a||!n||n>SIZE_MAX/sizeof *a||n>SIZE_MAX/sizeof(uint64_t))return 0;
 uint64_t *ids=malloc(n*sizeof *ids),*roots=malloc(n*sizeof *roots);if(!ids||!roots){free(ids);free(roots);return 0;}
 int ok=0;for(size_t i=0;i<n;i++){const tb_pr_row *r=a+i;if(!r->domain||r->domain>6048||r->level>=5||!r->root||r->root==UINT32_MAX||!r->node||r->node==UINT64_MAX)goto done;
  for(unsigned j=0;j<start[r->level];j++)if(r->bins[j])goto done;
  if(i&&cmp(a+i-1,r)>=0)goto done;
  if(i&&a[i-1].domain==r->domain&&a[i-1].level==r->level&&a[i-1].root!=r->root)goto done;
  ids[i]=r->node;roots[i]=((uint64_t)r->root<<32)|(r->domain*5+r->level);
 }
 qsort(ids,n,sizeof *ids,idcmp);qsort(roots,n,sizeof *roots,idcmp);for(size_t i=1;i<n;i++)if(ids[i]==ids[i-1]||((roots[i]>>32)==(roots[i-1]>>32)&&roots[i]!=roots[i-1]))goto done;
 /* Every finer row has all its exact ancestors in the same domain. */
 for(size_t i=0;i<n;i++)if(a[i].level){tb_pr_row k=a[i];k.level--;memset(k.bins,0,start[k.level]*sizeof k.bins[0]);if(!bsearch(&k,a,n,sizeof *a,cmp))goto done;}
 ok=1;
done:free(ids);free(roots);return ok;
}
static void put(unsigned char *p,uint64_t x,unsigned n){for(unsigned i=0;i<n;i++)p[i]=(unsigned char)(x>>(8*i));}
static int transfer(int fd,unsigned char *b,size_t n,int create){unsigned char r[1920];if(n>sizeof r)return 0;size_t pos=0;while(pos<n){ssize_t k=create?write(fd,b+pos,n-pos):read(fd,r+pos,n-pos);if(k<0&&errno==EINTR)continue;if(k<=0)return 0;pos+=(size_t)k;}return create||!memcmp(r,b,n);}
/* Physical rows are append ordered; the sorted RAM index never changes slots. */
static int make_index(tb_pr_row *rows,size_t n,tb_pr_row ***out){
 if(!rows||!n||n>SIZE_MAX/sizeof(tb_pr_row)||n>SIZE_MAX/sizeof(tb_pr_row *))return 0;
 tb_pr_row **ix=malloc(n*sizeof *ix),*sorted=malloc(n*sizeof *sorted);if(!ix||!sorted){free(ix);free(sorted);return 0;}
 for(size_t i=0;i<n;i++){if(rows[i].level>=5){free(ix);free(sorted);return 0;}ix[i]=rows+i;}
 qsort(ix,n,sizeof *ix,ptrcmp);for(size_t i=0;i<n;i++)sorted[i]=*ix[i];
 int ok=validate(sorted,n);free(sorted);if(!ok){free(ix);return 0;}*out=ix;return 1;
}
static void row_wire(const tb_pr_row *r,unsigned char b[1920]){
 memset(b,0,1920);put(b,r->domain,4);put(b+4,r->level,4);put(b+8,r->root,4);put(b+16,r->node,8);for(unsigned j=0;j<474;j++)put(b+24+4*j,(uint32_t)r->bins[j],4);
}
static int catalog_open(int dirfd,int create,uint64_t id,const tb_pr_row *rows,size_t seed,size_t n){
 int fd=openat(dirfd,"profit-catalog.a4",O_RDWR|O_CLOEXEC|O_NOFOLLOW|(create?(O_CREAT|O_EXCL):0),0600);if(fd<0)return -1;
 struct stat st;if(flock(fd,LOCK_EX|LOCK_NB)||fstat(fd,&st)||!S_ISREG(st.st_mode))goto fail;
 unsigned char b[1920]={0};memcpy(b,"A4PR0001",8);put(b+8,id,8);put(b+16,seed,8);if(!transfer(fd,b,24,create))goto fail;
 for(size_t i=0;i<n;i++){row_wire(rows+i,b);if(!transfer(fd,b,sizeof b,create))goto fail;}
 if(create){if(fdatasync(fd)||fsync(dirfd))goto fail;}else{ssize_t k;do{k=read(fd,b,1);}while(k<0&&errno==EINTR);if(k!=0)goto fail;}
 return fd;
fail:close(fd);return -1;
}
static int audit(void *ctx,const tb_pl_ref refs[5]){tb_pr *p=ctx;const tb_pr_row *last=NULL;for(unsigned l=0;l<5;l++){tb_pl_ref r=refs[l];if(!r.slot||r.slot>p->n)return 0;const tb_pr_row *x=p->rows+r.slot-1;if(x->level!=l||x->root!=r.root||x->node!=r.node)return 0;if(last&&(x->domain!=last->domain||memcmp(x->bins+start[l-1],last->bins+start[l-1],(474-start[l-1])*sizeof x->bins[0])))return 0;last=x;}return 1;}
tb_pr *tb_pr_open_growing(int dirfd,int create,uint64_t id,const tb_pr_row *rows,size_t seed,size_t n,size_t max_slots,size_t maxp){
 if((create!=0&&create!=1)||!id||!maxp||!rows||!seed||seed>n||n>max_slots||max_slots>(UINT64_MAX-24)/1920||max_slots>SIZE_MAX/sizeof *rows||(create&&seed!=n))return NULL;
 /* The original seed must obey the legacy sorted catalog contract. */
 if(!validate(rows,seed))return NULL;
 tb_pr *p=calloc(1,sizeof *p);if(!p)return NULL;p->fd=-1;p->rows=malloc(n*sizeof *rows);if(!p->rows)goto fail;memcpy(p->rows,rows,n*sizeof *rows);p->n=n;p->max_slots=max_slots;
 if(!make_index(p->rows,n,&p->index))goto fail;
 p->fd=catalog_open(dirfd,create,id,p->rows,seed,n);if(p->fd<0)goto fail;
 p->ledger=tb_pl_open(dirfd,create,id,max_slots,maxp);if(!p->ledger||!tb_pl_audit(p->ledger,audit,p))goto fail;return p;
fail:tb_pr_close(p);return NULL;
}
tb_pr *tb_pr_open(int dirfd,int create,uint64_t id,const tb_pr_row *rows,size_t n,size_t maxp){return tb_pr_open_growing(dirfd,create,id,rows,n,n,n,maxp);}
void tb_pr_close(tb_pr *p){if(p){tb_pl_close(p->ledger);if(p->fd>=0)close(p->fd);free(p->index);free(p->rows);free(p);}}
int tb_pr_state(const tb_pr *p,tb_pl_status *out){return p&&!p->blocked&&tb_pl_state(p->ledger,out);}
int tb_pr_admission(const tb_pr *p){return p&&!p->blocked&&tb_pl_admission(p->ledger);}
int tb_pr_reconcile(tb_pr *p,uint64_t e,uint64_t s,uint64_t o){return p&&!p->blocked&&tb_pl_reconcile(p->ledger,e,s,o);}
int tb_pr_extend(tb_pr *p,const tb_pr_row *added,size_t n){
 if(!p||p->blocked||!tb_pl_admission(p->ledger)||!added||!n||n>p->max_slots-p->n)return 0;
 size_t total=p->n+n;tb_pr_row *rows=malloc(total*sizeof *rows);tb_pr_row **ix=NULL;if(!rows)return 0;
 memcpy(rows,p->rows,p->n*sizeof *rows);memcpy(rows+p->n,added,n*sizeof *rows);
 if(!make_index(rows,total,&ix)){free(rows);return 0;}
 /* All validation/allocation precedes durable writes. Any partial write or
  * uncertain sync blocks the registry; recovery requires exact trusted bytes. */
 off_t end=lseek(p->fd,0,SEEK_END);int ok=end>=0&&(uint64_t)end==24+1920*(uint64_t)p->n;
 unsigned char wire[1920];for(size_t i=p->n;ok&&i<total;i++){row_wire(rows+i,wire);ok=transfer(p->fd,wire,sizeof wire,1);}
 if(!ok||fdatasync(p->fd)){p->blocked=1;free(ix);free(rows);return 0;}
 free(p->index);free(p->rows);p->rows=rows;p->index=ix;p->n=total;return 1;
}
int tb_pr_propose(tb_pr *p,uint64_t id,uint64_t gen,a4n_key k,const a4t_tensor *t){tb_pr_row keys[5];tb_pl_ref refs[5];if(!p||p->blocked||!tb_pr_keys(k,t,keys))return 0;for(unsigned l=0;l<5;l++){const tb_pr_row *x=find(p,keys+l);if(!x)return 0;refs[l]=(tb_pl_ref){(uint64_t)(x-p->rows)+1,x->node,x->root};}return tb_pl_propose(p->ledger,id,t->origin,gen,refs);}
int tb_pr_settle(tb_pr *p,uint64_t id,uint64_t seq,uint64_t close,double net){return p&&!p->blocked&&tb_pl_settle(p->ledger,id,seq,close,net);}
int tb_pr_lookup(const tb_pr *p,a4n_key k,const a4t_tensor *t,uint64_t ttl,uint64_t min,unsigned level,tb_pl_evidence *out){if(!out)return -1;*out=(tb_pl_evidence){0};tb_pr_row keys[5];if(!p||p->blocked||level>=5||!tb_pr_keys(k,t,keys))return -1;for(int l=4;l>=(int)level;l--){const tb_pr_row *x=find(p,keys+l);if(x&&tb_pl_lookup(p->ledger,(tb_pl_ref){(uint64_t)(x-p->rows)+1,x->node,x->root},t->origin,ttl,min,out))return l;}return -1;}
