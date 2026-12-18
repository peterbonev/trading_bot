#ifndef A4_SETTLEMENT_JOURNAL_H
#define A4_SETTLEMENT_JOURNAL_H
/* POSIX/Linux reference sidecar, not the native HyperROOT allocator. */
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <math.h>
#include <float.h>
#include <errno.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/file.h>
#include <sys/stat.h>
#define A4J_CAP 128u
#define A4J_BYTES 96u
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
typedef struct {uint64_t id,time,seq,close_time;double net;unsigned char fp[32];unsigned closed;} a4j_proposal;
typedef struct {unsigned char fp[32];uint64_t count,asof;double min_net;} a4j_node;
typedef struct {uint64_t last_seq,last_time,last_id;unsigned losses,halted,np,nn;a4j_proposal p[A4J_CAP];a4j_node n[A4J_CAP];} a4j_state;
typedef struct {int fd;unsigned blocked;a4j_state s;} a4j;
typedef struct {uint64_t kind,id,seq,time;unsigned char fp[32];double net;} a4j_event;
static inline void a4j_put(unsigned char *p,uint64_t u){for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(u>>(8*i));}
static inline uint64_t a4j_get(const unsigned char *p){uint64_t u=0;for(unsigned i=0;i<8;i++)u|=(uint64_t)p[i]<<(8*i);return u;}
static inline uint32_t a4j_crc(const unsigned char *p,size_t n){uint32_t c=UINT32_MAX;for(size_t i=0;i<n;i++){c^=p[i];for(unsigned j=0;j<8;j++)c=(c>>1)^((0u-(c&1u))&UINT32_C(0xedb88320));}return ~c;}
static inline void a4j_encode(const a4j_event *e,unsigned char b[A4J_BYTES]){memset(b,0,A4J_BYTES);memcpy(b,"A4JRN001",8);a4j_put(b+8,e->kind);a4j_put(b+16,e->id);a4j_put(b+24,e->seq);a4j_put(b+32,e->time);memcpy(b+40,e->fp,32);uint64_t u;memcpy(&u,&e->net,8);a4j_put(b+72,u);a4j_put(b+88,a4j_crc(b,88));}
static inline int a4j_decode(const unsigned char b[A4J_BYTES],a4j_event *e){if(memcmp(b,"A4JRN001",8)||a4j_get(b+80)||a4j_get(b+88)!=a4j_crc(b,88))return 0;e->kind=a4j_get(b+8);e->id=a4j_get(b+16);e->seq=a4j_get(b+24);e->time=a4j_get(b+32);memcpy(e->fp,b+40,32);uint64_t u=a4j_get(b+72);memcpy(&e->net,&u,8);return 1;}
static inline int a4j_find(const a4j_state *s,const unsigned char fp[32]){for(unsigned i=0;i<s->nn;i++)if(!memcmp(s->n[i].fp,fp,32))return (int)i;return -1;}
/* One record = one atomic logical event. State is staged before append. */
static inline int a4j_apply(a4j_state *s,const a4j_event *e){
 if(!e->time||e->time<s->last_time||!isfinite(e->net))return 0;
 if(e->kind==1){if(s->halted||!e->id||e->id<=s->last_id||e->seq||e->net!=0||s->np==A4J_CAP)return 0;a4j_proposal *p=&s->p[s->np++];*p=(a4j_proposal){.id=e->id,.time=e->time};memcpy(p->fp,e->fp,32);s->last_id=e->id;}
 else if(e->kind==2){if(!e->seq||e->seq<=s->last_seq||e->seq-s->last_seq!=1)return 0;unsigned i=0;while(i<s->np&&s->p[i].id!=e->id)i++;if(i==s->np||s->p[i].closed||e->time<=s->p[i].time||memcmp(e->fp,s->p[i].fp,32))return 0;
  int k=a4j_find(s,e->fp);if(e->net>0){if(k<0){if(s->nn==A4J_CAP)return 0;k=(int)s->nn++;s->n[k]=(a4j_node){.min_net=e->net};memcpy(s->n[k].fp,e->fp,32);}a4j_node *n=&s->n[k];if(n->count==UINT64_MAX)return 0;n->count++;n->asof=e->time;n->min_net=fmin(n->min_net,e->net);if(!s->halted)s->losses=0;}
  else{if(k>=0){s->n[k]=s->n[--s->nn];memset(&s->n[s->nn],0,sizeof s->n[0]);}if(s->losses<3)s->losses++;if(s->losses==3)s->halted=1;}
  s->p[i].closed=1;s->p[i].seq=e->seq;s->p[i].close_time=e->time;s->p[i].net=e->net;s->last_seq=e->seq;
 }else if(e->kind==3){unsigned char zero[32]={0};if(e->id||e->seq||e->net!=0||memcmp(e->fp,zero,32))return 0;s->halted=1;}
 else return 0;
 s->last_time=e->time;return 1;
}
static inline void a4j_close(a4j *j){if(j&&j->fd>=0){close(j->fd);j->fd=-1;}if(j)j->blocked=1;}
/* Caller owns dirfd and serializes all operations. create=1 is explicit bootstrap
 * only; never use it for recovery. No automatic truncation of uncertain tails. */
static inline int a4j_open(a4j *j,int dirfd,int create){if(!j)return 0;memset(j,0,sizeof *j);j->fd=-1;j->blocked=1;if(create!=0&&create!=1)return 0;
 int fd=openat(dirfd,"a4_settlement.jrn",O_RDWR|O_APPEND|O_CLOEXEC|O_NOFOLLOW|(create?(O_CREAT|O_EXCL):0),0600);if(fd<0)return 0;j->fd=fd;struct stat st;
 if(flock(fd,LOCK_EX|LOCK_NB)||fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_size<0||st.st_size%A4J_BYTES||(create&&(fsync(fd)||fsync(dirfd)))){a4j_close(j);return 0;}
 unsigned char b[A4J_BYTES];for(off_t pos=0;pos<st.st_size;pos+=A4J_BYTES){size_t got=0;while(got<A4J_BYTES){ssize_t n=pread(fd,b+got,A4J_BYTES-got,pos+(off_t)got);if(n<0&&errno==EINTR)continue;if(n<=0){a4j_close(j);return 0;}got+=(size_t)n;}a4j_event e;if(!a4j_decode(b,&e)||!a4j_apply(&j->s,&e)){a4j_close(j);return 0;}}
 j->blocked=0;return 1;
}
static inline int a4j_append(a4j *j,const a4j_event *e){if(!j||j->fd<0||j->blocked||!e)return 0;a4j_state next=j->s;if(!a4j_apply(&next,e))return 0;unsigned char b[A4J_BYTES];a4j_encode(e,b);size_t pos=0;while(pos<A4J_BYTES){ssize_t n=write(j->fd,b+pos,A4J_BYTES-pos);if(n<0&&errno==EINTR)continue;if(n<=0){j->blocked=1;return 0;}pos+=(size_t)n;}if(fdatasync(j->fd)){j->blocked=1;return 0;}j->s=next;return 1;}
static inline int a4j_propose(a4j *j,uint64_t id,uint64_t time,const unsigned char fp[32]){if(!fp)return 0;a4j_event e={.kind=1,.id=id,.time=time};memcpy(e.fp,fp,32);return a4j_append(j,&e);}
static inline int a4j_halt(a4j *j,uint64_t time){a4j_event e={.kind=3,.time=time};return a4j_append(j,&e);}
/* Exact duplicate is idempotent. Unknown/conflicting/gap event latches halt.
 * Fingerprint supplied by durable proposal, never recomputed at trade exit. */
static inline int a4j_settle(a4j *j,uint64_t id,uint64_t seq,uint64_t time,double net){if(!j||j->fd<0||j->blocked)return 0;unsigned i=0;while(i<j->s.np&&j->s.p[i].id!=id)i++;
 if(i<j->s.np){a4j_proposal *p=&j->s.p[i];if(p->closed&&p->seq==seq&&p->close_time==time&&p->net==net)return 1;a4j_event e={.kind=2,.id=id,.seq=seq,.time=time,.net=net};memcpy(e.fp,p->fp,32);if(a4j_append(j,&e))return 1;}
 if(!j->blocked&&!a4j_halt(j,time>j->s.last_time?time:(j->s.last_time?j->s.last_time:1)))j->blocked=1;
 return 0;
}
static inline int a4j_admission_open(const a4j *j){return j&&j->fd>=0&&!j->blocked&&!j->s.halted;}
#endif
