#include "trading_bot/elliott_wave.h"

#include <stdio.h>
#include <stdlib.h>

static int read_payload(unsigned n,tb_confirmed_pivot *out)
{
  for(unsigned i=0;i<n;i++)
  {
    unsigned long long at,confirmed;
    double price;
    int polarity;
    if(scanf("%lf %llu %llu %d",&price,&at,&confirmed,&polarity)!=4)return 0;
    out[i]=(tb_confirmed_pivot){price,(uint64_t)at,(uint64_t)confirmed,polarity};
  }
  return 1;
}

int main(void)
{
  char kind;
  while(scanf(" %c",&kind)==1)
  {
    if(kind=='E')
    {
      tb_confirmed_pivot p[6];unsigned long long asof,valid_until;
      if(!read_payload(6,p)||scanf("%llu %llu",&asof,&valid_until)!=2)return 2;
      tb_elliott_match m;int ok=tb_elliott_evaluate(p,(uint64_t)asof,(uint64_t)valid_until,&m);
      printf("E %d %d %llu %llu %.17g %.17g %.17g %.17g\n",ok,m.direction,
             (unsigned long long)m.valid_from,(unsigned long long)m.valid_until,
             m.ratio[0],m.ratio[1],m.ratio[2],m.ratio[3]);
    }
    else if(kind=='D')
    {
      unsigned n,max_skip;double tolerance;unsigned long long asof,valid_until;
      if(scanf("%u %u %lf %llu %llu",&n,&max_skip,&tolerance,&asof,&valid_until)!=5||!n)return 3;
      tb_confirmed_pivot *p=calloc((size_t)n,sizeof *p);if(!p)return 4;
      if(!read_payload(n,p)){free(p);return 4;}
      tb_elliott_hypothesis out[TB_ELLIOTT_MAX_HYPOTHESES];size_t required=0;
      int ok=tb_elliott_decompose(p,n,(uint64_t)asof,(uint64_t)valid_until,max_skip,tolerance,out,TB_ELLIOTT_MAX_HYPOTHESES,&required);
      free(p);
      printf("D %d %llu\n",ok,(unsigned long long)required);
      if(ok)for(size_t i=0;i<required;i++)
      {
        const tb_elliott_hypothesis *h=&out[i];
        printf("W %d %llu %llu %.17g %.17g %.17g %.17g",h->geometry.direction,
               (unsigned long long)h->geometry.valid_from,(unsigned long long)h->geometry.valid_until,
               h->geometry.ratio[0],h->geometry.ratio[1],h->geometry.ratio[2],h->geometry.ratio[3]);
        for(unsigned j=0;j<6;j++)printf(" %llu",(unsigned long long)h->indices[j]);
        putchar('\n');
      }
    }
    else return 5;
  }
  return ferror(stdin)||fflush(stdout)?6:0;
}
