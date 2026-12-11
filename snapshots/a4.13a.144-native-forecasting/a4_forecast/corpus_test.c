#include "teachers.h"
#include <assert.h>
int main(void){
 a4c_record r={0},z; r.fold=(a4c_fold){120,300,1};r.instrument=0;r.regime=2;r.side=0;r.horizon=30;
 a4t_bar b[61];for(int i=0;i<61;i++){double c=100*exp(i*.0001);b[i]=(a4t_bar){120+(unsigned)i,c,c,c,c};}assert(a4t_build(b,&r.tensor));r.teachers.origin=180;
 double ret[60],coef[5]={0,.25,.25,.25,.25};for(int i=0;i<60;i++)ret[i]=2;
 a4t_arima ar={119,1,60,0,.5};assert(a4e_arima(&r,&ar,180,2));assert(a4e_har(&r,119,180,ret,coef,1e-9));assert(a4e_vol(&r,2,119,180,4,2,.4,.1,.8,0));assert(a4e_vol(&r,3,119,180,4,2,.2,.1,.8,.1));assert(a4e_vol(&r,4,119,180,4,2,log(4),.15,.9,-.2));
 a4h_model hm={{.3,.3,.4},{{.8,.1,.1},{.1,.8,.1},{.1,.1,.8}},{0,1,2},{1,1,1}};a4h_filter hs={{.3,.3,.4},1};assert(a4e_hmm(&r,119,180,5,&hm,&hs));
 a4w_bank w={0};w.ready=w.updated=31;w.last=180;for(int i=0;i<5;i++)assert(a4w_init(w.frame+i,1,1));assert(a4e_wave(&r,119,&w));
 a4q_model qm[3]={0};double x=0;const double *xs[3]={&x,&x,&x};for(int i=0;i<3;i++){qm[i].d=1;qm[i].excursion=i!=0;qm[i].scale[0]=1;qm[i].b[1]=1;qm[i].b[2]=2;}assert(a4e_quantile(&r,119,180,qm,xs));
 a4p_var vm={0};vm.cadence=1;vm.count=60;for(int i=0;i<4;i++)vm.sd[i]=1;double last[4]={1,2,3,4};assert(a4e_var(&r,119,180,&vm,last));a4p_pca pm={0};pm.count=60;for(int i=0;i<4;i++){pm.sd[i]=pm.lambda[i]=pm.vec[i][i]=1;}assert(a4e_pca(&r,119,180,&pm,last));a4g_model gm={0};gm.d=gm.n=1;gm.rate=.1;gm.tree[0][0].feature=-1;assert(a4e_gbdt(&r,119,180,&gm,&x));assert(r.teachers.present==2047);
 r.n=3;r.c[0]=(a4t_candidate){1,1,180,210,2,.35};r.c[1]=(a4t_candidate){2,1,180,210,-3,.2};r.c[2]=(a4t_candidate){3,0,180,0,0,0};assert(a4t_argmax(r.c,r.n,180,300,&r.label,&r.gain));assert(a4c_valid(&r));
 FILE *f=tmpfile();assert(f&&a4c_write(f,&r));long bytes=ftell(f);assert(bytes>0);rewind(f);assert(a4c_read(f,&z)==1&&a4c_read(f,&z)==0);assert(z.label==1&&z.c[1].net==-3&&z.teachers.present==2047);assert(!memcmp(z.tensor.v,r.tensor.v,sizeof z.tensor.v));for(int i=0;i<11;i++)assert(!memcmp(z.teachers.source[i].value,r.teachers.source[i].value,a4c_width[i]*sizeof(double)));fclose(f);
 a4c_stream st={0};assert(a4c_admit(&st,&r)&&!a4c_admit(&st,&r));r.horizon=60;assert(a4c_admit(&st,&r));r.horizon=30;r.teachers.source[0].fit_end=120;assert(!a4c_valid(&r));r.teachers.source[0].fit_end=119;r.label=2;assert(!a4c_valid(&r));r.label=1;r.c[0].end=301;assert(!a4c_valid(&r));r.c[0].end=210;
 f=tmpfile();assert(f);assert(fwrite("A4CORP01",1,8,f)==8);rewind(f);assert(a4c_read(f,&z)==-1);fclose(f);
 printf("corpus checks PASS: 11 adapters, %ld-byte record, negative outcomes retained, cutoff/duplicate/truncation rejected\n",bytes);return 0;
}
