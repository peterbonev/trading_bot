#define _POSIX_C_SOURCE 200809L
#include "trading_bot/ratio_match.h"
#include <assert.h>
#include <fcntl.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
static tb_ratio_packet q,z;static unsigned char raw[TB_RATIO_WIRE_BYTES];
static HRNodeRef add(HRNodeStore *s,tb_ratio_packet *p){HRNodeRef r;assert(tb_ratio_pack(p,raw,sizeof raw)&&hr_node_store_allocate(s,raw,sizeof raw,&r)==HR_OK);return r;}
int main(void){
 char dir[]="/tmp/tbmatch-XXXXXX";assert(mkdtemp(dir));int fd=open(dir,O_RDONLY|O_DIRECTORY);assert(fd>=0);
 HRIdentityAllocator seed;hr_identity_allocator_init(&seed);HRRootID root;HRArenaID aid;HRDescriptorID desc;assert(hr_identity_alloc_root(&seed,&root)==HR_OK&&hr_identity_alloc_arena(&seed,&aid)==HR_OK&&hr_identity_alloc_descriptor(&seed,&desc)==HR_OK);
 HRNodeBackingSpec spec={aid,root,TB_RATIO_SCHEMA,sizeof raw,262144,15};HRNodeStore *s=hr_node_store_open(fd,1,&spec,desc,&seed,0);assert(s);
 q.origin=50400;q.version=1;q.trailing.origin=q.origin;q.trailing.version=2;q.trailing.window=240;q.trailing.n=1902;
 tb_match_policy p={.max_age=2000};for(unsigned f=0;f<6;f++){q.frame[f].mask=3|(UINT64_C(1)<<TB_R_REGIME);q.frame[f].v[1]=.5;q.frame[f].v[TB_R_REGIME]=1;p.required[f]=q.frame[f].mask;}p.ratio[1]=.125;p.trailing[0]=.25;
 z=q;z.origin=z.trailing.origin=49920;HRNodeRef exact=add(s,&z);z.frame[0].v[1]=.5625;HRNodeRef approx=add(s,&z);z=q;z.origin=z.trailing.origin=49680;HRNodeRef tie=add(s,&z);z.frame[5].v[TB_R_REGIME]=-1;HRNodeRef regime=add(s,&z);z.frame[5].v[TB_R_REGIME]=1;z.frame[0].mask|=UINT64_C(1)<<4;HRNodeRef mask=add(s,&z);z.frame[0].mask=q.frame[0].mask;z.trailing.v[0]=.5;HRNodeRef far=add(s,&z);
 HRNodeMember m[6]={{exact,50000},{approx,50000},{tie,50000},{regime,50000},{mask,50000},{far,50000}};tb_match_result r;HRNodeMembership v={NULL,0,50399};
 assert(tb_ratio_search(s,&v,&q,&p,&r)==HR_OK&&r.kind==TB_MATCH_UNKNOWN&&r.examined==0);
 v.members=m+1;v.count=1;assert(tb_ratio_search(s,&v,&q,&p,&r)==HR_OK&&r.kind==TB_MATCH_APPROX&&r.ref.identity.node_id==approx.identity.node_id&&r.score==.5);
 v.members=m+3;v.count=3;assert(tb_ratio_search(s,&v,&q,&p,&r)==HR_OK&&r.kind==TB_MATCH_UNKNOWN&&r.examined==3);
 v.members=m;v.count=6;assert(tb_ratio_search(s,&v,&q,&p,&r)==HR_OK&&r.kind==TB_MATCH_EXACT&&r.ref.identity.node_id==exact.identity.node_id&&r.matched==3&&r.examined==6);
 p.max_age=100;assert(tb_ratio_search(s,&v,&q,&p,&r)==HR_OK&&r.kind==TB_MATCH_UNKNOWN);p.max_age=2000;
 p.ratio[TB_R_REGIME]=1;assert(tb_ratio_search(s,&v,&q,&p,&r)==HR_ERR_INVALID);p.ratio[TB_R_REGIME]=0;
 v.asof=q.origin;assert(tb_ratio_search(s,&v,&q,&p,&r)==HR_ERR_INVALID);v.asof=50399;
 m[5].attached_at=49000;assert(tb_ratio_search(s,&v,&q,&p,&r)!=HR_OK&&r.kind==0&&r.examined==0);m[5].attached_at=50000;
 HRNodeRef save=m[5].ref;m[5].ref=exact;assert(tb_ratio_search(s,&v,&q,&p,&r)!=HR_OK&&r.kind==0);m[5].ref=save;
 m[5].ref.arena_id++;assert(tb_ratio_search(s,&v,&q,&p,&r)!=HR_OK&&r.kind==0);m[5].ref=save;
 q.frame[0].mask&=~(UINT64_C(1)<<TB_R_REGIME);q.frame[0].v[TB_R_REGIME]=0;assert(tb_ratio_search(s,&v,&q,&p,&r)==HR_ERR_INVALID);q.frame[0].mask=p.required[0];q.frame[0].v[TB_R_REGIME]=1;
 hr_node_store_close(s);s=hr_node_store_open(fd,0,&spec,desc,&seed,6);assert(s);assert(tb_ratio_search(s,&v,&q,&p,&r)==HR_OK&&r.kind==TB_MATCH_EXACT&&r.ref.identity.node_id==exact.identity.node_id);
 hr_node_store_close(s);assert(!unlinkat(fd,"nodes.hr",0));close(fd);assert(!rmdir(dir));puts("ratio match PASS: attached-view only, exact/approx/unknown, tie, masks, regime, TTL, invalid view, restart");return 0;
}
