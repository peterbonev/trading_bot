#define _POSIX_C_SOURCE 200809L
#include "trading_bot/ratio_wire.h"
#include "hr_node_backing.h"
#include <assert.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
static tb_ratio_packet a,b;static unsigned char raw[TB_RATIO_WIRE_BYTES],recovered[TB_RATIO_WIRE_BYTES];
int main(void){
 char dir[]="/tmp/tbratio-XXXXXX";assert(mkdtemp(dir));int fd=open(dir,O_RDONLY|O_DIRECTORY);assert(fd>=0);
 const unsigned step[6]={1,5,15,30,60,240};a.origin=50001;a.version=1;a.trailing.origin=a.origin;a.trailing.version=2;a.trailing.window=240;a.trailing.n=1902;
 for(unsigned f=0;f<6;f++){a.frame[f].mask=3;a.frame[f].v[0]=(double)(a.origin%step[f])/step[f];a.frame[f].v[1]=.125*(f+1);}
 for(unsigned i=0;i<1902;i++)a.trailing.v[i]=(double)i/8;
 assert(tb_ratio_pack(&a,raw,sizeof raw));HRNodeBackingSpec s={8,3,TB_RATIO_SCHEMA,sizeof raw,131072,15};HRNodeBacking *store=hr_node_backing_open(fd,1,&s,0);assert(store);uint64_t ordinal=99;
 assert(hr_node_backing_append(store,(HRNodeBackingRef){100,200,0},raw,sizeof raw,&ordinal)==HR_OK&&ordinal==0);hr_node_backing_close(store);
 store=hr_node_backing_open(fd,0,&s,1);assert(store);HRNodeBackingRef ref;assert(hr_node_backing_read(store,0,&ref,recovered,sizeof recovered)==HR_OK&&ref.node_id==100&&ref.descriptor_id==200&&ref.arena_offset==0&&!memcmp(raw,recovered,sizeof raw));assert(tb_ratio_unpack(recovered,sizeof recovered,&b)&&b.origin==a.origin&&b.frame[5].mask==3&&b.frame[5].v[1]==.75&&b.trailing.v[1901]==a.trailing.v[1901]);hr_node_backing_close(store);
 assert(!unlinkat(fd,"nodes.hr",0));close(fd);assert(!rmdir(dir));puts("ratio/backing integration PASS: canonical bytes and recorded identity recovered after reopen");return 0;
}
