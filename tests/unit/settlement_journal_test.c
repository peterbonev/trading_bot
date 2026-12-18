#define _POSIX_C_SOURCE 200809L
#include "settlement_journal.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
int main(void){
 char dir[]="/tmp/a4j-XXXXXX";assert(mkdtemp(dir));int d=open(dir,O_RDONLY|O_DIRECTORY);assert(d>=0);a4j j,q;unsigned char a[32]={1},b[32]={2};
 assert(!a4j_open(&j,d,0));assert(a4j_open(&j,d,1));assert(!a4j_open(&q,d,0));assert(!a4j_open(&q,d,1));
 assert(a4j_propose(&j,1,60,a));assert(a4j_settle(&j,1,1,61,.03));assert(a4j_propose(&j,2,62,a));assert(a4j_settle(&j,2,2,63,.02));int k=a4j_find(&j.s,a);assert(k>=0&&j.s.n[k].count==2&&j.s.n[k].min_net==.02);
 assert(a4j_propose(&j,3,64,b));assert(a4j_settle(&j,3,3,65,.04));assert(a4j_propose(&j,4,66,a));assert(a4j_settle(&j,4,4,67,-1));assert(a4j_find(&j.s,a)<0&&a4j_find(&j.s,b)>=0);assert(a4j_settle(&j,4,4,67,-1)&&j.s.last_seq==4);
 assert(a4j_propose(&j,5,68,a));assert(a4j_propose(&j,6,69,b));assert(a4j_propose(&j,7,70,b));assert(a4j_settle(&j,5,5,71,0));assert(a4j_settle(&j,6,6,72,-1));assert(j.s.halted&&!a4j_admission_open(&j));assert(!a4j_propose(&j,8,73,a));
 a4j_close(&j);assert(a4j_open(&j,d,0));assert(j.s.halted&&j.s.losses==3&&j.s.last_seq==6&&j.s.nn==0);assert(a4j_settle(&j,7,7,74,.01));assert(j.s.halted&&j.s.losses==3);assert(a4j_find(&j.s,b)>=0);a4j_close(&j);
 int fd=openat(d,"a4_settlement.jrn",O_WRONLY|O_APPEND);assert(fd>=0&&write(fd,"x",1)==1);close(fd);assert(!a4j_open(&j,d,0)&&!a4j_admission_open(&j));
 assert(!unlinkat(d,"a4_settlement.jrn",0));assert(a4j_open(&j,d,1));assert(a4j_propose(&j,1,79,a));assert(!a4j_settle(&j,1,2,80,1)&&j.s.halted);a4j_close(&j);assert(a4j_open(&j,d,0)&&j.s.halted);a4j_close(&j);
 fd=openat(d,"a4_settlement.jrn",O_RDWR);assert(fd>=0);unsigned char x=1;assert(pwrite(fd,&x,1,41)==1);close(fd);assert(!a4j_open(&j,d,0));assert(!unlinkat(d,"a4_settlement.jrn",0));close(d);assert(!rmdir(dir));
 puts("A4.13A.157 PASS: proposal binding, positive-only evidence, invalidation, persistent halt, recovery, corruption and partial-tail rejection");
}
