#define _POSIX_C_SOURCE 200809L
#include "profit_registry.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
static a4t_tensor t;
static void assign(tb_pr_row *r,unsigned base){for(unsigned l=0;l<5;l++){r[l].root=base+l;r[l].node=100+base+l;}}
int main(void){
 char dir[]="/tmp/tbpr-XXXXXX";assert(mkdtemp(dir));int d=open(dir,O_RDONLY|O_DIRECTORY);assert(d>=0);
 a4n_key k={0,2,0,15,1},other={0,2,1,15,1};t.origin=60;for(unsigned f=0;f<5;f++)for(unsigned j=0;j<60/a4t_minutes[f];j++)t.mask[f][j]=1;
 tb_pr_row r[10],bad[10];assert(tb_pr_keys(k,&t,r)&&tb_pr_keys(other,&t,r+5));assign(r,10);assign(r+5,20);
 memcpy(bad,r,sizeof r);bad[5].node=bad[0].node;assert(!tb_pr_open(d,1,17,bad,10,100));memcpy(bad,r,sizeof r);bad[5].root=bad[0].root;assert(!tb_pr_open(d,1,17,bad,10,100));memcpy(bad,r,sizeof r);bad[4].bins[468]=1;assert(!tb_pr_open(d,1,17,bad,10,100));
 tb_pr *p=tb_pr_open(d,1,17,r,10,100);assert(p);assert(!tb_pr_propose(p,1,1,k,&t));assert(tb_pr_reconcile(p,0,0,0));assert(tb_pr_propose(p,1,1,k,&t));assert(tb_pr_settle(p,1,1,61,.03));
 tb_pl_evidence e;t.origin=120;assert(tb_pr_lookup(p,k,&t,100,1,4,&e)==4&&e.count==1);assert(tb_pr_lookup(p,other,&t,100,1,0,&e)==-1);
 t.v[0][0][0]=4;assert(tb_pr_lookup(p,k,&t,100,1,0,&e)==3);assert(!tb_pr_propose(p,2,1,k,&t));t.v[0][0][0]=0;
 assert(tb_pr_propose(p,2,1,k,&t));assert(tb_pr_settle(p,2,2,121,0));t.origin=180;assert(tb_pr_lookup(p,k,&t,100,1,0,&e)==-1);assert(tb_pr_propose(p,3,2,other,&t));assert(tb_pr_settle(p,3,3,181,.02));tb_pr_close(p);
 memcpy(bad,r,sizeof r);bad[4].node=999;assert(!tb_pr_open(d,0,17,bad,10,100));assert(!tb_pr_open(d,0,18,r,10,100));p=tb_pr_open(d,0,17,r,10,100);assert(p&&!tb_pr_reconcile(p,5,3,0)&&tb_pr_reconcile(p,6,3,0));t.origin=240;assert(tb_pr_lookup(p,other,&t,100,1,4,&e)==4);assert(tb_pr_lookup(p,k,&t,100,1,0,&e)==-1);tb_pr_close(p);
 int fd=openat(d,"profit-catalog.a4",O_WRONLY|O_APPEND);assert(fd>=0&&write(fd,"x",1)==1);close(fd);assert(!tb_pr_open(d,0,17,r,10,100));assert(!unlinkat(d,"profit-catalog.a4",0)&&!unlinkat(d,"profit-ledger.a4",0));close(d);assert(!rmdir(dir));puts("A168B registry PASS");return 0;
}
