#define _POSIX_C_SOURCE 200809L
#include "profit_ledger.h"
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include <sys/wait.h>
static void refs(tb_pl_ref a[5],uint64_t base){for(unsigned i=0;i<5;i++)a[i]=(tb_pl_ref){base+i,100000+base+i,50+i};}
static void expect(tb_pl *p,uint64_t events,uint64_t seq,uint64_t open,unsigned halted){tb_pl_status s;assert(tb_pl_state(p,&s)&&s.events==events&&s.settlements==seq&&s.open==open&&s.halted==halted);}
int main(void){
 char dir[]="/tmp/tbpl-XXXXXX";assert(mkdtemp(dir));int d=open(dir,O_RDONLY|O_DIRECTORY);assert(d>=0);tb_pl_ref a[5],b[5],c[5];refs(a,1);refs(b,6);refs(c,11);tb_pl_evidence e;
 assert(!tb_pl_open(d,0,9,10000,10000));tb_pl *p=tb_pl_open(d,1,9,10000,10000);assert(p&&!tb_pl_admission(p)&&!tb_pl_open(d,0,9,10000,10000));assert(!tb_pl_propose(p,1,60,1,a));assert(tb_pl_reconcile(p,0,0,0));
 assert(tb_pl_propose(p,1,60,1,a)&&tb_pl_settle(p,1,1,61,.03));for(unsigned i=0;i<5;i++)assert(tb_pl_lookup(p,a[i],62,10,1,&e)&&e.count==1&&e.min_net==.03);
 assert(tb_pl_propose(p,2,62,1,a)&&tb_pl_propose(p,3,63,2,a));assert(tb_pl_settle(p,3,2,64,-.01));for(unsigned i=0;i<5;i++)assert(!tb_pl_lookup(p,a[i],65,10,1,&e));assert(tb_pl_settle(p,2,3,65,.02));for(unsigned i=0;i<5;i++)assert(!tb_pl_lookup(p,a[i],66,10,1,&e));
 assert(tb_pl_propose(p,4,66,2,a)&&tb_pl_settle(p,4,4,67,.04));assert(tb_pl_settle(p,4,4,67,.04));expect(p,8,4,0,0);assert(tb_pl_lookup(p,a[4],68,2,1,&e)&&e.count==1&&e.min_net==.04);assert(!tb_pl_lookup(p,a[4],70,2,1,&e));
 tb_pl_ref bad[5];refs(bad,1);bad[0].node++;assert(!tb_pl_propose(p,5,68,1,bad));
 /* 1,000 additional distinct nodes and 1,000 proposals, beyond A157/A158 limits. */
 uint64_t time=68;for(uint64_t id=5;id<=1004;id++){tb_pl_ref q[5];refs(q,16+5*((id-5)%200));assert(tb_pl_propose(p,id,time++,3,q));assert(tb_pl_settle(p,id,id,time++,.01));}
 expect(p,2008,1004,0,0);tb_pl_close(p);assert(!tb_pl_open(d,0,10,10000,10000));p=tb_pl_open(d,0,9,10000,10000);assert(p&&!tb_pl_admission(p));assert(!tb_pl_reconcile(p,2007,1004,0));assert(tb_pl_reconcile(p,2008,1004,0));refs(bad,16+5*199);assert(tb_pl_lookup(p,bad[4],time,100,5,&e)&&e.count==5);
 for(uint64_t id=1005;id<=1008;id++)assert(tb_pl_propose(p,id,time++,4,id==1008?c:b));
 for(uint64_t id=1005;id<=1007;id++){assert(tb_pl_settle(p,id,id,time++,id==1006?0:-.01));}assert(!tb_pl_admission(p));expect(p,2015,1007,1,1);assert(tb_pl_settle(p,1008,1008,time++,.02));expect(p,2016,1008,0,1);tb_pl_close(p);
 p=tb_pl_open(d,0,9,10000,10000);assert(p&&tb_pl_reconcile(p,2016,1008,0)&&!tb_pl_admission(p));tb_pl_close(p);
 int fd=openat(d,"profit-ledger.a4",O_RDWR);assert(fd>=0);struct stat st;assert(!fstat(fd,&st));unsigned char tail[TB_PL_RECORD];assert(pread(fd,tail,sizeof tail,st.st_size-TB_PL_RECORD)==TB_PL_RECORD);
 /* Every possible partial final-record length is rejected. */
 for(unsigned i=1;i<TB_PL_RECORD;i++){assert(!ftruncate(fd,st.st_size-TB_PL_RECORD+i));assert(!tb_pl_open(d,0,9,10000,10000));assert(pwrite(fd,tail,sizeof tail,st.st_size-TB_PL_RECORD)==TB_PL_RECORD);}
 assert(!ftruncate(fd,st.st_size-TB_PL_RECORD));p=tb_pl_open(d,0,9,10000,10000);assert(p&&!tb_pl_reconcile(p,2016,1008,0));tb_pl_close(p);assert(pwrite(fd,tail,sizeof tail,st.st_size-TB_PL_RECORD)==TB_PL_RECORD);
 unsigned char x=tail[16]^1;assert(pwrite(fd,&x,1,st.st_size-TB_PL_RECORD+16)==1);assert(!tb_pl_open(d,0,9,10000,10000));close(fd);assert(!unlinkat(d,"profit-ledger.a4",0));
 /* A process exits immediately after durable proposal, without close(). */
 pid_t child=fork();assert(child>=0);if(!child){p=tb_pl_open(d,1,11,100,100);if(!p||!tb_pl_reconcile(p,0,0,0)||!tb_pl_propose(p,1,60,1,a))_exit(1);_exit(0);}int status;assert(waitpid(child,&status,0)==child&&WIFEXITED(status)&&WEXITSTATUS(status)==0);
 p=tb_pl_open(d,0,11,100,100);assert(p&&tb_pl_reconcile(p,1,0,1));assert(!tb_pl_settle(p,1,2,61,.1));expect(p,2,0,1,1);assert(tb_pl_settle(p,1,1,62,.1));expect(p,3,1,0,1);tb_pl_close(p);assert(!unlinkat(d,"profit-ledger.a4",0));close(d);assert(!rmdir(dir));
 puts("A168A PASS: 1008 proposals, 1000 distinct added nodes, durable five-level invalidation, restart, 191 torn tails, rollback watermark and process exit");return 0;
}
