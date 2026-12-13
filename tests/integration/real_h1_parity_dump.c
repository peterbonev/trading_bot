/* Offline independent TBQSEQ01 paired H1 decoder. No execution authority. */
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <float.h>
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
typedef struct {uint64_t a,b;} interval;
static uint64_t le(const unsigned char *p){uint64_t x=0;for(unsigned i=0;i<8;i++)x|=(uint64_t)p[i]<<(8*i);return x;}
static double real(const unsigned char *p){uint64_t x=le(p);double d;memcpy(&d,&x,8);return d;}
static int get(FILE *f,uint64_t *v){unsigned char p[8];if(fread(p,1,8,f)!=8)return 0;*v=le(p);return 1;}
static int put(uint64_t v){unsigned char p[8];for(unsigned i=0;i<8;i++)p[i]=(unsigned char)(v>>(8*i));return fwrite(p,1,8,stdout)==8;}
static int pd(double d){uint64_t v;memcpy(&v,&d,8);return put(v);}
typedef struct {uint64_t h,last,mask,gap;double b[4],a[4];int active;} hour;
static void update(double *p,double v){if(v>p[1])p[1]=v;if(v<p[2])p[2]=v;p[3]=v;}
static int emit(const hour *s,uint64_t maxgap){
 if(!s->active||s->mask!=((UINT64_C(1)<<60)-1)||s->gap>maxgap||(s->h+60)*60000-s->last>maxgap)return 1;
 if(!put(s->h))return 0;
 for(unsigned i=0;i<4;i++)if(!pd(s->b[i]))return 0;
 for(unsigned i=0;i<4;i++)if(!pd(s->a[i]))return 0;
 return 1;
}
int main(int argc,char **argv){
 if(argc!=2)return 2;
 FILE *f=fopen(argv[1],"rb");if(!f)return 2;
 uint64_t start,end,n,maxgap,prev=0;interval *s=NULL;int rc=3;
 if(!get(f,&start)||!get(f,&end)||!get(f,&n)||!get(f,&maxgap)||!start||start>=end||start%60||end%60||end>UINT64_MAX/60000||end-start>366*1440||!n||n>1000000||!maxgap)goto done;
 s=calloc((size_t)n,sizeof *s);if(!s)goto done;
 for(size_t j=0;j<(size_t)n;j++){
  if(!get(f,&s[j].a)||!get(f,&s[j].b)||s[j].a<prev||s[j].a>=s[j].b||s[j].b>UINT64_MAX/60000)goto done;
  prev=s[j].b;
 }
 if(fgetc(f)!=EOF||ferror(f))goto done;
 uint64_t expected=0;size_t k=0;
 for(uint64_t h=start;h<end;h+=60){
  while(k<(size_t)n&&s[k].b<=h)k++;
  uint64_t minutes=0;
  for(size_t j=k;j<(size_t)n&&s[j].a<h+60;j++){
   uint64_t lo=s[j].a>h?s[j].a:h,hi=s[j].b<h+60?s[j].b:h+60;
   if(hi>lo)minutes+=hi-lo;
  }
  if(minutes==60)expected++;
 }
 unsigned char raw[32];if(fread(raw,1,8,stdin)!=8||memcmp(raw,"TBQSEQ01",8)||!put(expected))goto done;
 uint64_t seq=0,last=0;k=0;hour x={0};size_t nr;
 while((nr=fread(raw,1,32,stdin))==32){
  uint64_t i=le(raw),t=le(raw+8),m=t/60000,h=m/60*60;double b=real(raw+16),a=real(raw+24);
  if(seq==UINT64_MAX||i!=seq+1||!t||t<last||m<start||m>=end||!isfinite(b)||!isfinite(a)||b<=0||a<b)goto done;
  while(k<(size_t)n&&s[k].b<=m)k++;
  if(k==(size_t)n||s[k].a>m)goto done;
  if(!x.active||h!=x.h){
   if(!emit(&x,maxgap))goto done;
   x=(hour){.h=h,.last=h*60000,.b={b,b,b,b},.a={a,a,a,a},.active=1};
  }
  uint64_t gap=t-x.last;if(gap>x.gap)x.gap=gap;
  x.mask|=UINT64_C(1)<<(m-h);x.last=t;update(x.b,b);update(x.a,a);seq=i;last=t;
 }
 if(nr||ferror(stdin)||!feof(stdin)||!seq||!emit(&x,maxgap)||fflush(stdout))goto done;
 rc=0;
 done: free(s);fclose(f);return rc;
}
