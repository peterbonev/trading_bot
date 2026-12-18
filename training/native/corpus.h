#ifndef A4_CORPUS_H
#define A4_CORPUS_H
#include "training.h"
#include <stdio.h>
#include <float.h>
/* Canonical little-endian binary64 record; no raw struct serialization. */
_Static_assert(sizeof(double)==8 && DBL_MANT_DIG==53 && DBL_MAX_EXP==1024,"binary64 required");
static const unsigned a4c_width[11]={1,1,1,1,1,10,10,9,4,5,1};
typedef struct {uint64_t begin,end;unsigned id;} a4c_fold;
typedef struct {a4c_fold fold;unsigned instrument,regime,side,horizon; a4t_tensor tensor;a4t_teachers teachers;size_t n;a4t_candidate c[63];unsigned label;double gain;} a4c_record;
static inline int a4c_valid(const a4c_record *r){
 if(!r||!r->fold.id||!r->fold.begin||r->fold.end<=r->fold.begin||r->instrument>=4||r->regime>=3||r->side>=2||!(r->horizon==5||r->horizon==15||r->horizon==30||r->horizon==60)||!r->n||r->n>63)return 0;
 uint64_t t=r->tensor.origin;if(t%60||t<r->fold.begin||t-r->fold.begin<60||t>=r->fold.end||r->fold.end-t<r->horizon||r->teachers.origin!=t||r->teachers.present>=2048)return 0;
 for(int f=0;f<5;f++)for(unsigned j=0;j<60;j++){unsigned v=j<60/a4t_minutes[f];if(r->tensor.mask[f][j]!=v)return 0;for(int k=0;k<6;k++){double x=r->tensor.v[f][j][k];if(!isfinite(x)||(!v&&x!=0))return 0;}}
 for(unsigned i=0;i<11;i++)if(r->teachers.present&(1u<<i)){const a4t_evidence *e=&r->teachers.source[i];if(e->origin!=t||!e->fit_end||e->fit_end>=r->fold.begin||e->id!=i||e->width!=a4c_width[i])return 0;for(unsigned j=0;j<e->width;j++)if(!isfinite(e->value[j]))return 0;}
 /* Ineligible rows have no execution outcome; canonical zero fields. All
  * eligible losses are retained, independently of the selected label. */
 for(size_t i=0;i<r->n;i++){a4t_candidate a=r->c[i];if(i&&a.id<=r->c[i-1].id)return 0;if(!a.eligible&&(a.end||a.net!=0||a.margin!=0))return 0;if(a.eligible&&a.end>t+r->horizon)return 0;}
 unsigned id;double gain;return a4t_argmax(r->c,r->n,t,r->fold.end,&id,&gain)&&id==r->label&&gain==r->gain;
}
static inline int a4c_put(FILE *f,uint64_t u){unsigned char b[8];for(int i=0;i<8;i++)b[i]=(unsigned char)(u>>(8*i));return fwrite(b,1,8,f)==8;}
static inline int a4c_get(FILE *f,uint64_t *u){unsigned char b[8];if(fread(b,1,8,f)!=8)return 0;*u=0;for(int i=0;i<8;i++)*u|=(uint64_t)b[i]<<(8*i);return 1;}
static inline int a4c_pd(FILE *f,double v){uint64_t u; if(v==0)v=0;memcpy(&u,&v,8);return a4c_put(f,u);}
static inline int a4c_gd(FILE *f,double *v){uint64_t u;if(!a4c_get(f,&u))return 0;memcpy(v,&u,8);return isfinite(*v);}
/* Each record has its own magic/version. EOF vs corruption distinguished by
 * read return 0 vs -1. No CRC or authentication; external hash required. */
static inline int a4c_write(FILE *f,const a4c_record *r){
 if(!f||!a4c_valid(r)||fwrite("A4CORP01",1,8,f)!=8)return 0;
#define P(v) if(!a4c_put(f,(v)))return 0
#define D(v) if(!a4c_pd(f,(v)))return 0
 P(r->fold.id);P(r->fold.begin);P(r->fold.end);P(r->tensor.origin);P(r->instrument);P(r->regime);P(r->side);P(r->horizon);P(r->teachers.present);P(r->n);P(r->label);D(r->gain);
 for(int i=0;i<5;i++)for(unsigned j=0;j<60/a4t_minutes[i];j++)for(int k=0;k<6;k++){D(r->tensor.v[i][j][k]);}
 for(unsigned i=0;i<11;i++)if(r->teachers.present&(1u<<i)){const a4t_evidence *e=r->teachers.source+i;P(e->fit_end);for(unsigned j=0;j<e->width;j++){D(e->value[j]);}}
 for(size_t i=0;i<r->n;i++){a4t_candidate a=r->c[i];P(a.id);P(a.eligible);P(a.end);D(a.net);D(a.margin);}
#undef P
#undef D
 return 1;
}
static inline int a4c_read(FILE *f,a4c_record *out){
 if(!f||!out)return -1;
 unsigned char magic[8];size_t n=fread(magic,1,8,f);if(!n&&feof(f)&&!ferror(f))return 0;if(n!=8||memcmp(magic,"A4CORP01",8))return -1;
 a4c_record r={0};uint64_t u;
#define U(v) if(!a4c_get(f,&(v)))return -1
#define B(v,max) do{U(u);if(u>(max))return -1;(v)=u;}while(0)
#define D(v) if(!a4c_gd(f,&(v)))return -1
 B(r.fold.id,UINT32_MAX);U(r.fold.begin);U(r.fold.end);U(r.tensor.origin);B(r.instrument,3);B(r.regime,2);B(r.side,1);B(r.horizon,60);B(r.teachers.present,2047);B(r.n,63);B(r.label,63);D(r.gain);r.teachers.origin=r.tensor.origin;
 for(int i=0;i<5;i++)for(unsigned j=0;j<60/a4t_minutes[i];j++){r.tensor.mask[i][j]=1;for(int k=0;k<6;k++){D(r.tensor.v[i][j][k]);}}
 for(unsigned i=0;i<11;i++)if(r.teachers.present&(1u<<i)){a4t_evidence *e=r.teachers.source+i;e->id=i;e->origin=r.tensor.origin;e->width=a4c_width[i];U(e->fit_end);for(unsigned j=0;j<e->width;j++){D(e->value[j]);}}
 for(size_t i=0;i<r.n;i++){a4t_candidate *a=r.c+i;B(a->id,63);B(a->eligible,1);a->origin=r.tensor.origin;U(a->end);D(a->net);D(a->margin);}
#undef U
#undef B
#undef D
 if(!a4c_valid(&r))return -1;
 *out=r;return 1;
}
/* Stream validator: ordered nonoverlapping folds, strict per-fold record key.
 * Different instrument/regime/side/horizon rows may share an origin. */
typedef struct {a4c_fold fold;uint64_t origin;unsigned key;} a4c_stream;
static inline int a4c_admit(a4c_stream *s,const a4c_record *r){
 if(!s||!a4c_valid(r))return 0;
 unsigned k=(((r->instrument*3+r->regime)*2+r->side)*61+r->horizon);
 if(s->fold.id){if(r->fold.id==s->fold.id){if(r->fold.begin!=s->fold.begin||r->fold.end!=s->fold.end||r->tensor.origin<s->origin||(r->tensor.origin==s->origin&&k<=s->key))return 0;}else if(r->fold.id<=s->fold.id||r->fold.begin<=s->fold.end)return 0;}
 *s=(a4c_stream){r->fold,r->tensor.origin,k};return 1;
}
#endif
