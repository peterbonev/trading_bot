#define _POSIX_C_SOURCE 200809L
#include "trading_bot/ratio_wire.h"
#include "hr_node_store.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static tb_ratio_packet a,b;static unsigned char raw[TB_RATIO_WIRE_BYTES];
int main(void){
 char dir[]="/tmp/tbrstore-XXXXXX";assert(mkdtemp(dir));int fd=open(dir,O_RDONLY|O_DIRECTORY);assert(fd>=0);
 const unsigned step[6]={1,5,15,30,60,240};a.origin=50001;a.version=1;a.trailing.origin=a.origin;a.trailing.version=2;a.trailing.window=240;a.trailing.n=1902;
 for(unsigned f=0;f<6;f++){a.frame[f].mask=3;a.frame[f].v[0]=(double)(a.origin%step[f])/step[f];a.frame[f].v[1]=.125*(f+1);}
 for(unsigned i=0;i<1902;i++)a.trailing.v[i]=(double)i/8;
 assert(tb_ratio_pack(&a,raw,sizeof raw));HRIdentityAllocator seed;hr_identity_allocator_init(&seed);HRRootID root;HRArenaID aid;HRDescriptorID desc;
 assert(hr_identity_alloc_root(&seed,&root)==HR_OK&&hr_identity_alloc_arena(&seed,&aid)==HR_OK&&hr_identity_alloc_descriptor(&seed,&desc)==HR_OK);
 HRNodeBackingSpec spec={aid,root,TB_RATIO_SCHEMA,sizeof raw,131072,15};HRNodeStore *s=hr_node_store_open(fd,1,&spec,desc,&seed,0);assert(s);
 HRNodeRef r,q;assert(hr_node_store_allocate(s,raw,sizeof raw,&r)==HR_OK&&r.record.kind==HR_DESC_NODE);const unsigned char *p;size_t n;assert(hr_node_store_read(s,&r,&p,&n)==HR_OK&&n==sizeof raw&&!memcmp(p,raw,n));hr_node_store_close(s);
 s=hr_node_store_open(fd,0,&spec,desc,&seed,1);assert(s&&hr_node_store_ref(s,0,&q)==HR_OK);assert(q.identity.node_id==r.identity.node_id&&q.identity.root_id==r.identity.root_id&&q.record.descriptor_id==r.record.descriptor_id&&q.record.arena_offset==r.record.arena_offset&&q.arena_id==r.arena_id);
 assert(hr_node_store_read(s,&r,&p,&n)==HR_OK&&n==sizeof raw&&!memcmp(p,raw,n)&&tb_ratio_unpack(p,n,&b)&&b.origin==a.origin&&b.frame[5].mask==3&&b.frame[5].v[1]==.75&&b.trailing.v[1901]==a.trailing.v[1901]);
 assert(hr_node_store_allocate(s,raw,sizeof raw,&q)==HR_OK&&q.identity.node_id==r.identity.node_id+1&&q.record.descriptor_id==r.record.descriptor_id+2&&q.record.arena_offset==32768);hr_node_store_close(s);
 assert(!unlinkat(fd,"nodes.hr",0));close(fd);assert(!rmdir(dir));puts("ratio native Node store PASS: canonical 17952-byte payload reconstructed at identical native reference");return 0;
}
