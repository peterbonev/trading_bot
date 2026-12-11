#include "replay_builder.h"
#include <assert.h>
#include <stdio.h>
static a4t_bar b[61];static a4r_tick q[301];
int main(int argc,char **argv){
 a4c_record r,z; a4c_stream st={0};FILE *f=argc==2?fopen(argv[1],"wb"):tmpfile();assert(f);
 for(unsigned fold=1;fold<=3;fold++)for(unsigned side=0;side<2;side++){
  uint64_t base=fold*240,origin=base+60;for(unsigned i=0;i<61;i++)b[i]=(a4t_bar){base+i,100,100.1,99.9,100};
  for(unsigned i=0;i<301;i++){double x=100+(side?-1:1)*(double)i*.002;q[i]=(a4r_tick){origin*60000+i*1000,fold,x-.01,x+.01};}
  a4r_plan p[3]={{1,1,side?101:99,side?99.7:100.3,.1,20,1,1},{2,1,side?101:99,side?98:102,.01,20,100,0},{3,0,0,0,0,0,0,0}};
  a4c_fold fd={base,base+120,fold};assert(a4r_build(b,q,301,p,3,fd,0,2,side,5,1000,NULL,&r));assert(r.label==1&&r.c[0].net>0&&r.c[1].net<0&&!r.c[2].eligible);assert(a4c_admit(&st,&r)&&a4c_write(f,&r));
  q[100].session++;assert(!a4r_build(b,q,301,p,3,fd,0,2,side,5,1000,NULL,&z));q[100].session--;
  assert(!a4r_build(b,q,300,p,3,fd,0,2,side,5,1000,NULL,&z));assert(!a4r_build(b,q,301,p,3,fd,0,2,side,5,999,NULL,&z));
  b[10].t--;assert(!a4r_build(b,q,301,p,3,fd,0,2,side,5,1000,NULL,&z));
 }
 assert(!fflush(f));if(argc!=2){rewind(f);for(unsigned i=0;i<6;i++)assert(a4c_read(f,&z)==1&&z.label==1);assert(a4c_read(f,&z)==0);}assert(!fclose(f));puts("A161 PASS: causal window, executable quotes, costs, long/short, fold guards and corpus roundtrip");
}
