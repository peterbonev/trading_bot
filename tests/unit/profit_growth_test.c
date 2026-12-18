#define _POSIX_C_SOURCE 200809L
#include "registry_router.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
static a4t_tensor t;
static a4g_model model;
static void assign(tb_pr_row *r,unsigned root,unsigned node){for(unsigned l=0;l<5;l++){r[l].root=root+l;r[l].node=node+l;}}
int main(void){
 char dir[]="/tmp/tbpg-XXXXXX";assert(mkdtemp(dir));int d=open(dir,O_RDONLY|O_DIRECTORY);assert(d>=0);
 a4n_key k={0,2,0,15,2},earlier={0,2,0,15,1};t.origin=60;for(unsigned f=0;f<5;f++)for(unsigned j=0;j<60/a4t_minutes[f];j++)t.mask[f][j]=1;
 tb_pr_row rows[11],bad;assert(tb_pr_keys(k,&t,rows));assign(rows,10,100);
 assert(tb_pr_keys(earlier,&t,rows+5));assign(rows+5,20,200);
 t.v[0][0][0]=4;tb_pr_row tmp[5];assert(tb_pr_keys(k,&t,tmp));rows[10]=tmp[4];rows[10].root=14;rows[10].node=300;t.v[0][0][0]=0;
 tb_pr *p=tb_pr_open_growing(d,1,55,rows,5,5,11,100);assert(p);assert(!tb_pr_extend(p,rows+5,5));assert(tb_pr_reconcile(p,0,0,0));
 assert(tb_pr_propose(p,1,1,k,&t)&&tb_pr_settle(p,1,1,61,.001));
 bad=rows[10];bad.node=100;assert(!tb_pr_extend(p,&bad,1));assert(!tb_pr_extend(p,rows,1));
 assert(tb_pr_extend(p,rows+5,5));assert(tb_pr_extend(p,rows+10,1));assert(!tb_pr_extend(p,rows+10,1));assert(!tb_pr_open_growing(d,0,55,rows,5,11,11,100));
 tb_pl_evidence e;t.origin=120;assert(tb_pr_lookup(p,k,&t,100,1,4,&e)==4&&e.count==1);assert(tb_pr_lookup(p,earlier,&t,100,1,0,&e)==-1);
 t.v[0][0][0]=4;assert(tb_pr_lookup(p,k,&t,100,1,4,&e)==-1);assert(tb_pr_lookup(p,k,&t,100,1,0,&e)==3);
 assert(tb_pr_propose(p,2,1,k,&t)&&tb_pr_settle(p,2,2,121,0));t.origin=180;assert(tb_pr_lookup(p,k,&t,100,1,0,&e)==-1);t.v[0][0][0]=0;assert(tb_pr_lookup(p,k,&t,200,1,4,&e)==4); /* unaffected sibling leaf */
 /* New domain gets no evidence until actual positive closes, then can route. */
 for(uint64_t id=3;id<=32;id++){t.origin=id*60;assert(tb_pr_propose(p,id,2,earlier,&t)&&tb_pr_settle(p,id,id,t.origin+1,.001));}
 t.origin=1980;model.id=a4n_id(earlier);model.generation=2;model.ready=1;model.fit_end=60;model.qualified_end=120;for(unsigned i=0;i<474;i++)model.scale[i]=1;model.w[A4N_PARAMS-10]=4;model.w[A4N_PARAMS-1]=.003;
 tb_pr_calibration cal={earlier,2,1920,100,.9,1};assert(tb_pr_nn_route(p,&model,earlier,&t,100,.35,&cal)==A4N_ACCEPT);
 assert(tb_pr_nn_route(p,&model,earlier,&t,100,.36,&cal)==A4N_REJECT);cal.generation=1;assert(tb_pr_nn_route(p,&model,earlier,&t,100,.35,&cal)==A4N_REJECT);cal.generation=2;cal.verified=0;assert(tb_pr_nn_route(p,&model,earlier,&t,100,.35,&cal)==A4N_REJECT);cal.verified=1;
 t.v[0][0][0]=4;assert(tb_pr_nn_route(p,&model,earlier,&t,100,.35,&cal)==A4N_REJECT);t.v[0][0][0]=0;
 tb_pr_close(p);assert(!tb_pr_open(d,0,55,rows,5,100));assert(!tb_pr_open_growing(d,0,55,rows,5,10,11,100));
 p=tb_pr_open_growing(d,0,55,rows,5,11,11,100);assert(p&&tb_pr_nn_route(p,&model,earlier,&t,100,.35,&cal)==A4N_FLATTEN);assert(tb_pr_reconcile(p,64,32,0));assert(tb_pr_nn_route(p,&model,earlier,&t,100,.35,&cal)==A4N_ACCEPT);
 for(uint64_t id=33;id<=35;id++){t.origin=id*60;assert(tb_pr_propose(p,id,2,earlier,&t)&&tb_pr_settle(p,id,id,t.origin+1,-.01));}t.origin=2160;assert(tb_pr_nn_route(p,&model,earlier,&t,100,.35,&cal)==A4N_FLATTEN);tb_pr_close(p);
 /* Full trusted manifest required; partial extension and full-row rollback refused. */
 int fd=openat(d,"profit-catalog.a4",O_RDWR);assert(fd>=0);struct stat st;assert(!fstat(fd,&st));assert(st.st_size==24+11*1920);assert(!ftruncate(fd,st.st_size-1));assert(!tb_pr_open_growing(d,0,55,rows,5,11,11,100));assert(!ftruncate(fd,st.st_size-1920));assert(!tb_pr_open_growing(d,0,55,rows,5,11,11,100));close(fd);
 assert(!unlinkat(d,"profit-catalog.a4",0)&&!unlinkat(d,"profit-ledger.a4",0));close(d);assert(!rmdir(dir));puts("A168C PASS: append-only slots, inactive new identities, profitable activation, exact calibrated NN route, recovery and halt");return 0;
}
