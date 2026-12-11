#define _POSIX_C_SOURCE 200809L
#include "profit_ledger.h"
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <float.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/file.h>
#include <sys/stat.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
typedef struct { tb_pl_ref ref; uint64_t count,asof,invalidated; double min_net; } node;
typedef struct { uint64_t origin,generation,seq,close; double net; tb_pl_ref refs[5]; } proposal;
typedef struct { uint64_t kind,id,seq,time,generation,ordinal; tb_pl_ref refs[5]; double net; } event;
struct tb_pl { int fd; unsigned blocked,reconciled; uint64_t last_time; tb_pl_status s; node *nodes; proposal *props; size_t nc,pc,maxn,maxp; };
static void put(unsigned char *p,uint64_t v){for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(v>>(8*i));}
static uint64_t get(const unsigned char *p){uint64_t v=0;for(unsigned i=0;i<8;i++)v|=(uint64_t)p[i]<<(8*i);return v;}
static uint32_t crc(const unsigned char *p,size_t n){uint32_t c=UINT32_MAX;for(size_t i=0;i<n;i++){c^=p[i];for(unsigned j=0;j<8;j++)c=(c>>1)^((0u-(c&1u))&UINT32_C(0xedb88320));}return ~c;}
static int same(tb_pl_ref a,tb_pl_ref b){return a.slot==b.slot&&a.node==b.node&&a.root==b.root;}
static int empty(tb_pl_ref a){return !a.slot&&!a.node&&!a.root;}
static int ref_ok(tb_pl_ref a){return a.slot&&a.node&&a.node!=UINT64_MAX&&a.root&&a.root!=UINT32_MAX;}
static void encode(const event *e,unsigned char b[TB_PL_RECORD]){
 memset(b,0,TB_PL_RECORD);memcpy(b,"A4PL0001",8);put(b+8,e->kind);put(b+16,e->id);put(b+24,e->seq);put(b+32,e->time);put(b+40,e->generation);
 for(unsigned i=0;i<5;i++){put(b+48+24*i,e->refs[i].slot);put(b+56+24*i,e->refs[i].node);put(b+64+24*i,e->refs[i].root);}
 uint64_t u;memcpy(&u,&e->net,8);put(b+168,u);put(b+176,e->ordinal);put(b+184,crc(b,184));
}
static int decode(const unsigned char b[TB_PL_RECORD],event *e){
 if(memcmp(b,"A4PL0001",8)||get(b+184)!=crc(b,184))return 0;
 *e=(event){.kind=get(b+8),.id=get(b+16),.seq=get(b+24),.time=get(b+32),.generation=get(b+40),.ordinal=get(b+176)};
 for(unsigned i=0;i<5;i++){uint64_t r=get(b+64+24*i);if(r>UINT32_MAX)return 0;e->refs[i]=(tb_pl_ref){get(b+48+24*i),get(b+56+24*i),(uint32_t)r};}
 uint64_t u=get(b+168);memcpy(&e->net,&u,8);return isfinite(e->net);
}
/* Capacity expansion changes storage only, not the logical state. */
static void *grow(void *old,size_t *cap,size_t need,size_t limit,size_t width){
 if(need<=*cap)return old;
 if(need>limit||limit>SIZE_MAX/width)return NULL;
 size_t n=*cap?*cap:1;while(n<need)n=n>limit/2?limit:n*2;
 void *v=realloc(old,n*width);if(!v)return NULL;
 memset((unsigned char*)v+*cap*width,0,(n-*cap)*width);*cap=n;return v;
}
static int prepare(tb_pl *p,const event *e){
 if(!e->time||e->time<p->last_time||p->s.events==UINT64_MAX||e->ordinal!=p->s.events+1||!isfinite(e->net))return 0;
 if(e->kind==1){
  if(p->s.halted||e->id!=p->s.proposals+1||!e->id||e->id>p->maxp||e->seq||!e->generation||e->net!=0)return 0;
  size_t need=0;for(unsigned i=0;i<5;i++){tb_pl_ref r=e->refs[i];if(!ref_ok(r)||r.slot>p->maxn)return 0;for(unsigned j=0;j<i;j++)if(r.slot==e->refs[j].slot||(r.root==e->refs[j].root&&r.node==e->refs[j].node))return 0;if(r.slot<=p->nc&&p->nodes[r.slot-1].ref.slot&&!same(r,p->nodes[r.slot-1].ref))return 0;if(r.slot>need)need=(size_t)r.slot;}
  void *a=grow(p->nodes,&p->nc,need,p->maxn,sizeof(node));if(!a)return 0;p->nodes=a;
  a=grow(p->props,&p->pc,(size_t)e->id,p->maxp,sizeof(proposal));if(!a)return 0;p->props=a;
 }else if(e->kind==2){
  if(!e->id||e->id>p->s.proposals||!e->seq||e->seq<=p->s.settlements||e->seq-p->s.settlements!=1||e->generation)return 0;
  proposal *a=p->props+e->id-1;if(a->seq||e->time<=a->origin)return 0;
  for(unsigned i=0;i<5;i++){if(!empty(e->refs[i]))return 0;node *n=p->nodes+a->refs[i].slot-1;if(e->net>0&&a->origin>n->invalidated&&n->count==UINT64_MAX)return 0;}
 }else if(e->kind==3){if(e->id||e->seq||e->generation||e->net!=0)return 0;for(unsigned i=0;i<5;i++)if(!empty(e->refs[i]))return 0;}
 else return 0;
 return 1;
}
/* No allocation, I/O or possible error after durable commit. */
static void apply(tb_pl *p,const event *e){
 if(e->kind==1){proposal *a=p->props+e->id-1;*a=(proposal){.origin=e->time,.generation=e->generation};memcpy(a->refs,e->refs,sizeof a->refs);for(unsigned i=0;i<5;i++)p->nodes[a->refs[i].slot-1].ref=a->refs[i];p->s.proposals++;p->s.open++;}
 else if(e->kind==2){proposal *a=p->props+e->id-1;for(unsigned i=0;i<5;i++){node *n=p->nodes+a->refs[i].slot-1;if(e->net<=0){n->count=0;n->asof=0;n->min_net=0;n->invalidated=e->time;}else if(a->origin>n->invalidated){n->min_net=n->count?fmin(n->min_net,e->net):e->net;n->count++;n->asof=e->time;}}
  a->seq=e->seq;a->close=e->time;a->net=e->net;p->s.settlements++;p->s.open--;if(e->net<=0){if(p->s.losses<3)p->s.losses++;if(p->s.losses==3)p->s.halted=1;}else if(!p->s.halted)p->s.losses=0;
 }else p->s.halted=1;
 p->s.events++;p->last_time=e->time;
}
static int write_record(int fd,const event *e){unsigned char b[TB_PL_RECORD];encode(e,b);size_t pos=0;while(pos<sizeof b){ssize_t n=write(fd,b+pos,sizeof b-pos);if(n<0&&errno==EINTR)continue;if(n<=0)return 0;pos+=(size_t)n;}return fdatasync(fd)==0;}
static int read_record(int fd,off_t pos,event *e){unsigned char b[TB_PL_RECORD];size_t n=0;while(n<sizeof b){ssize_t k=pread(fd,b+n,sizeof b-n,pos+(off_t)n);if(k<0&&errno==EINTR)continue;if(k<=0)return 0;n+=(size_t)k;}return decode(b,e);}
static int append(tb_pl *p,event *e){if(!p||p->blocked||p->s.events==UINT64_MAX)return 0;e->ordinal=p->s.events+1;if(!prepare(p,e))return 0;if(!write_record(p->fd,e)){p->blocked=1;p->reconciled=0;return 0;}apply(p,e);return 1;}
void tb_pl_close(tb_pl *p){if(!p)return;if(p->fd>=0)close(p->fd);free(p->nodes);free(p->props);free(p);}
tb_pl *tb_pl_open(int dirfd,int create,uint64_t ledger_id,size_t maxn,size_t maxp){
 if((create!=0&&create!=1)||!ledger_id||!maxn||!maxp||maxn>SIZE_MAX/sizeof(node)||maxp>SIZE_MAX/sizeof(proposal))return NULL;
 tb_pl *p=calloc(1,sizeof *p);if(!p)return NULL;p->fd=-1;p->maxn=maxn;p->maxp=maxp;
 p->fd=openat(dirfd,"profit-ledger.a4",O_RDWR|O_APPEND|O_CLOEXEC|O_NOFOLLOW|(create?(O_CREAT|O_EXCL):0),0600);
 struct stat st;if(p->fd<0||flock(p->fd,LOCK_EX|LOCK_NB)||fstat(p->fd,&st)||!S_ISREG(st.st_mode))goto fail;
 if(create){event h={.id=ledger_id};if(!write_record(p->fd,&h)||fsync(dirfd))goto fail;return p;}
 if(st.st_size<TB_PL_RECORD||st.st_size%TB_PL_RECORD)goto fail;
 event h;if(!read_record(p->fd,0,&h)||h.kind||h.id!=ledger_id||h.seq||h.time||h.generation||h.ordinal||h.net!=0)goto fail;for(unsigned i=0;i<5;i++)if(!empty(h.refs[i]))goto fail;
 for(off_t pos=TB_PL_RECORD;pos<st.st_size;pos+=TB_PL_RECORD){event e;if(!read_record(p->fd,pos,&e)||!prepare(p,&e))goto fail;apply(p,&e);}return p;
fail:tb_pl_close(p);return NULL;
}
int tb_pl_state(const tb_pl *p,tb_pl_status *out){if(!p||!out||p->blocked)return 0;*out=p->s;return 1;}
int tb_pl_reconcile(tb_pl *p,uint64_t events,uint64_t settlements,uint64_t open){if(!p)return 0;p->reconciled=0;if(p->blocked||events!=p->s.events||settlements!=p->s.settlements||open!=p->s.open)return 0;p->reconciled=1;return 1;}
int tb_pl_admission(const tb_pl *p){return p&&!p->blocked&&p->reconciled&&!p->s.halted;}
int tb_pl_propose(tb_pl *p,uint64_t id,uint64_t origin,uint64_t generation,const tb_pl_ref refs[5]){if(!tb_pl_admission(p)||!refs)return 0;event e={.kind=1,.id=id,.time=origin,.generation=generation};memcpy(e.refs,refs,sizeof e.refs);return append(p,&e);}
int tb_pl_settle(tb_pl *p,uint64_t id,uint64_t seq,uint64_t close,double net){
 if(!p||p->blocked||!p->reconciled)return 0;
 if(id&&id<=p->s.proposals){proposal *a=p->props+id-1;if(a->seq&&a->seq==seq&&a->close==close&&a->net==net)return 1;}
 event e={.kind=2,.id=id,.seq=seq,.time=close,.net=net};if(append(p,&e))return 1;
 if(!p->blocked){event halt={.kind=3,.time=p->last_time?p->last_time:1};if(!append(p,&halt)){p->blocked=1;p->reconciled=0;}}return 0;
}
int tb_pl_lookup(const tb_pl *p,tb_pl_ref ref,uint64_t origin,uint64_t ttl,uint64_t min_count,tb_pl_evidence *out){
 if(!out)return 0;
 *out=(tb_pl_evidence){0};if(!tb_pl_admission(p)||!ref_ok(ref)||ref.slot>p->nc||!ttl||!min_count||p->last_time>=origin)return 0;
 const node *n=p->nodes+ref.slot-1;if(!same(ref,n->ref)||n->count<min_count||!n->asof||n->asof>=origin||origin-n->asof>ttl||n->min_net<=0)return 0;*out=(tb_pl_evidence){n->count,n->asof,n->min_net};return 1;
}
/* Cold startup audit of every immutable proposal binding. */
int tb_pl_audit(const tb_pl *p,int (*check)(void *,const tb_pl_ref[5]),void *ctx){
 if(!p||p->blocked||!check)return 0;
 for(uint64_t i=0;i<p->s.proposals;i++)if(!check(ctx,p->props[i].refs))return 0;
 return 1;
}
