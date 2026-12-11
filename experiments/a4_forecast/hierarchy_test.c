#include "hierarchy.h"
#include <assert.h>
#include <stdio.h>
static a4h_store s;
static a4t_tensor t;
int main(void){
 for(unsigned f=0;f<5;f++)for(unsigned j=0;j<60/a4t_minutes[f];j++)t.mask[f][j]=1;
 a4n_key k={0,2,0,15,1};a4h_proposal a,b,q,old; a4h_node n;
 t.origin=60;assert(a4h_make(k,&t,&a));assert(a4h_settle(&s,&a,1,61,.03));
 t.origin=120;assert(a4h_make(k,&t,&old));t.v[0][0][0]=4;assert(a4h_make(k,&t,&b));assert(a4h_lookup(&s,&b,100,1,4,&n)==-1);assert(a4h_lookup(&s,&b,100,1,0,&n)==3);
 k.side=1;assert(a4h_make(k,&t,&q));assert(a4h_lookup(&s,&q,100,1,0,&n)==-1);k.side=0;
 assert(a4h_settle(&s,&b,2,121,-.01));t.origin=180;assert(a4h_make(k,&t,&q));assert(a4h_lookup(&s,&q,100,1,0,&n)==-1);
 t.v[0][0][0]=0;assert(a4h_make(k,&t,&q));assert(a4h_lookup(&s,&q,200,1,0,&n)==4); /* distinct leaf still exists */
 /* Loss on an ancestor must veto fallback but not unrelated leaf evidence;
  * risk policy must independently decide whether to forbid sibling leaves. */
 assert(a4h_settle(&s,&old,3,181,.02));t.origin=240;assert(a4h_make(k,&t,&q));assert(a4h_lookup(&s,&q,200,2,0,&n)==4); /* leaf count can grow */
 t.v[0][0][0]=4;assert(a4h_make(k,&t,&q));assert(a4h_lookup(&s,&q,200,1,0,&n)==-1); /* old positive cannot resurrect ancestors */
 assert(!a4h_settle(&s,&q,5,241,.01));assert(s.last_seq==3);
 puts("A158 PASS: nested keys, domain isolation, exact/fallback, invalidation, stale-positive veto and sequence guard");
}
