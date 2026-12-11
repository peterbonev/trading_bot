#define _POSIX_C_SOURCE 200809L
#include "trading_bot/ratio_forest.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static tb_ratio_packet q;static tb_match_policy p;
static void origin(uint64_t t){q.origin=q.trailing.origin=t;}
static void check(HRNodeForest *f,unsigned kind,HRNodeID id){tb_match_result r;assert(tb_forest_search(f,&q,&p,&r)==HR_OK&&r.kind==kind&&r.ref.identity.node_id==id);}
int main(void){
 char dir[]="/tmp/tbforest-XXXXXX";assert(mkdtemp(dir));int fd=open(dir,O_RDONLY|O_DIRECTORY);assert(fd>=0);
 HRIdentityAllocator seed;hr_identity_allocator_init(&seed);HRRootID root;HRArenaID aid;HRDescriptorID desc;assert(hr_identity_alloc_root(&seed,&root)==HR_OK&&hr_identity_alloc_arena(&seed,&aid)==HR_OK&&hr_identity_alloc_descriptor(&seed,&desc)==HR_OK);
 HRNodeBackingSpec spec={aid,root,TB_RATIO_SCHEMA,TB_RATIO_WIRE_BYTES,524288,15};HRNodeForest *f=hr_nf_open(fd,1,&spec,desc,&seed,16,0,0);assert(f);
 q.version=1;q.trailing.version=2;q.trailing.window=240;q.trailing.n=1902;origin(50400);p.max_age=10000;
 for(unsigned i=0;i<6;i++){q.frame[i].mask=3;q.frame[i].v[1]=.5;p.required[i]=3;}
 HRNodeRef a,b,c,d,e,g,bad;HRForestEvidence ev;HRForestState st;
 check(f,TB_MATCH_UNKNOWN,0);assert(tb_forest_begin(f,&q,p.required,1,&a)==HR_OK);origin(50640);check(f,TB_MATCH_UNKNOWN,0);assert(tb_forest_begin(f,&q,p.required,1,&bad)==HR_ERR_STATE&&bad.identity.node_id==0);
 hr_nf_close(f);f=hr_nf_open(fd,0,&spec,desc,&seed,16,1,1);assert(f&&hr_nf_state(f,&st)==HR_OK&&st.pending==a.identity.node_id);check(f,TB_MATCH_UNKNOWN,0);
 assert(hr_nf_settle(f,a.identity.node_id,2,50415,.01)==HR_ERR_INVALID);assert(hr_nf_settle(f,a.identity.node_id,1,50415,.01)==HR_OK);check(f,TB_MATCH_EXACT,a.identity.node_id);
 assert(hr_nf_settle(f,a.identity.node_id,1,50415,.01)==HR_OK&&hr_nf_settle(f,a.identity.node_id,1,50415,.02)==HR_ERR_INVALID);
 assert(tb_forest_begin(f,&q,p.required,2,&b)==HR_OK&&hr_nf_settle(f,b.identity.node_id,2,50655,.005)==HR_OK);origin(50880);check(f,TB_MATCH_EXACT,a.identity.node_id);
 assert(hr_nf_evidence(f,a.identity.node_id,&ev)==HR_OK&&ev.state==HR_NF_ATTACHED&&ev.count==2&&ev.min_net==.005&&ev.ref.record.arena_offset==a.record.arena_offset);assert(hr_nf_evidence(f,b.identity.node_id,&ev)==HR_OK&&ev.state==HR_NF_MERGED);
 q.frame[0].v[1]=.75;assert(tb_forest_begin(f,&q,p.required,2,&c)==HR_OK&&hr_nf_settle(f,c.identity.node_id,3,50895,.02)==HR_OK);
 origin(51120);q.frame[0].v[1]=.5;assert(tb_forest_begin(f,&q,p.required,2,&d)==HR_OK&&hr_nf_settle(f,d.identity.node_id,4,51135,-.01)==HR_OK);origin(51360);check(f,TB_MATCH_UNKNOWN,0);assert(hr_nf_evidence(f,a.identity.node_id,&ev)==HR_OK&&ev.state==HR_NF_INVALIDATED);q.frame[0].v[1]=.75;check(f,TB_MATCH_EXACT,c.identity.node_id);
 q.frame[0].v[1]=.6;assert(tb_forest_begin(f,&q,p.required,2,&e)==HR_OK&&hr_nf_settle(f,e.identity.node_id,5,51375,-.02)==HR_OK);origin(51600);assert(tb_forest_begin(f,&q,p.required,2,&g)==HR_OK&&hr_nf_settle(f,g.identity.node_id,6,51615,0)==HR_OK);origin(51840);assert(hr_nf_state(f,&st)==HR_OK&&st.halted&&st.losses==3&&st.nodes==6&&st.events==12&&st.settlements==6&&!st.pending);assert(tb_forest_begin(f,&q,p.required,2,&bad)==HR_ERR_STATE);check(f,TB_MATCH_UNKNOWN,0);
 hr_nf_close(f);assert(!hr_nf_open(fd,0,&spec,desc,&seed,16,6,11));f=hr_nf_open(fd,0,&spec,desc,&seed,16,6,12);assert(f&&hr_nf_state(f,&st)==HR_OK&&st.halted&&st.losses==3);assert(hr_nf_settle(f,g.identity.node_id,6,51615,0)==HR_OK);q.frame[0].v[1]=.75;check(f,TB_MATCH_EXACT,c.identity.node_id);assert(tb_forest_begin(f,&q,p.required,2,&bad)==HR_ERR_STATE);
 const HRNodeStore *s;HRNodeMembership v;const unsigned char *raw;size_t n;tb_ratio_packet decoded;assert(hr_nf_view(f,51839,&s,&v)==HR_OK&&v.count==1&&hr_node_store_read(s,&a,&raw,&n)==HR_OK&&tb_ratio_unpack(raw,n,&decoded)&&decoded.origin==50400&&decoded.frame[0].v[1]==.5);hr_nf_close(f);
 int corrupt=openat(fd,"membership.hr",O_RDWR);assert(corrupt>=0);unsigned char x;assert(pread(corrupt,&x,1,96+72)==1);x^=1;assert(pwrite(corrupt,&x,1,96+72)==1);assert(!hr_nf_open(fd,0,&spec,desc,&seed,16,6,12));close(corrupt);
 assert(!unlinkat(fd,"membership.hr",0)&&!unlinkat(fd,"nodes.hr",0));
 /* Two-file allocation/event gap is deliberately fail-closed, not repaired. */
 f=hr_nf_open(fd,1,&spec,desc,&seed,16,0,0);assert(f);origin(52080);
 int extra=openat(fd,"membership.hr",O_WRONLY|O_APPEND);assert(extra>=0&&write(extra,"X",1)==1);close(extra);
 assert(tb_forest_begin(f,&q,p.required,1,&bad)==HR_ERR_IO&&bad.identity.node_id==0);assert(hr_nf_state(f,&st)==HR_ERR_STATE);hr_nf_close(f);
 assert(!hr_nf_open(fd,0,&spec,desc,&seed,16,1,1)&&!hr_nf_open(fd,0,&spec,desc,&seed,16,0,0));
 assert(!unlinkat(fd,"membership.hr",0)&&!unlinkat(fd,"nodes.hr",0));close(fd);assert(!rmdir(dir));puts("native ratio forest PASS: pending invisible, same Node attach, positive merge, exact invalidation, unrelated survivor, duplicate, restart and persistent three-loss halt");return 0;
}
