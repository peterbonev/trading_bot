#ifndef A4_WAVE_H
#define A4_WAVE_H
#include <math.h>
#include <stdint.h>
#include <string.h>
/* Log price, velocity per minute, acceleration per minute squared. */
typedef struct {double x[3],p[3][3];} a4w_state;
static inline int a4w_valid(const a4w_state *s){
 double l[3][3]={{0}};
 for(int i=0;i<3;i++){
  if(!isfinite(s->x[i]))return 0;
  for(int j=0;j<3;j++)if(!isfinite(s->p[i][j])||fabs(s->p[i][j]-s->p[j][i])>1e-10*fmax(1.,fabs(s->p[i][j])))return 0;
  for(int j=0;j<=i;j++){double v=s->p[i][j];for(int k=0;k<j;k++)v-=l[i][k]*l[j][k];if(i==j){if(!(v>0)||!isfinite(v))return 0;l[i][j]=sqrt(v);}else l[i][j]=v/l[j][j];}
 }return 1;
}
static inline int a4w_init(a4w_state *s,double y,double variance){
 if(!isfinite(y)||!isfinite(variance)||variance<=0)return 0;
 a4w_state n={0};n.x[0]=y;for(int i=0;i<3;i++)n.p[i][i]=variance;*s=n;return 1;
}
/* Constant acceleration transition, continuous white jerk process noise. */
static inline int a4w_predict(const a4w_state *s,double dt,double q,a4w_state *out){
 if(!a4w_valid(s)||!isfinite(dt)||dt<=0||dt>1440||!isfinite(q)||q<=0)return 0;
 double d2=dt*dt,d3=d2*dt,d4=d3*dt,d5=d4*dt;
 double f[3][3]={{1,dt,d2/2},{0,1,dt},{0,0,1}},w[3][3]={{d5/20,d4/8,d3/6},{d4/8,d3/3,d2/2},{d3/6,d2/2,dt}};
 a4w_state n={0};
 for(int i=0;i<3;i++){for(int k=0;k<3;k++)n.x[i]+=f[i][k]*s->x[k];for(int j=0;j<=i;j++){double v=q*w[i][j];for(int k=0;k<3;k++)for(int l=0;l<3;l++)v+=f[i][k]*s->p[k][l]*f[j][l];n.p[i][j]=n.p[j][i]=v;}}
 if(!a4w_valid(&n))return 0;
 *out=n;return 1;
}
/* Joseph-form covariance update. Output committed only on success. */
static inline int a4w_update(a4w_state *s,double y,double dt,double q,double r){
 if(!isfinite(y)||!isfinite(r)||r<=0)return 0;
 a4w_state p,n={0};if(!a4w_predict(s,dt,q,&p))return 0;
 double d=p.p[0][0]+r,k[3],a[3][3];if(!isfinite(d)||d<=0)return 0;
 for(int i=0;i<3;i++){k[i]=p.p[i][0]/d;n.x[i]=p.x[i]+k[i]*(y-p.x[0]);for(int j=0;j<3;j++)a[i][j]=(i==j?1.:0.)-(j==0?k[i]:0.);}
 for(int i=0;i<3;i++)for(int j=0;j<=i;j++){double v=k[i]*r*k[j];for(int l=0;l<3;l++)for(int m=0;m<3;m++)v+=a[i][l]*p.p[l][m]*a[j][m];n.p[i][j]=n.p[j][i]=v;}
 if(!a4w_valid(&n))return 0;
 *s=n;return 1;
}
/* Continuous evidence, not hardcoded trade signals. */
static inline int a4w_evidence(const a4w_state *s,double out[2]){
 if(!a4w_valid(s))return 0;
 double v=s->x[1]/sqrt(s->p[1][1]),a=s->x[2]/sqrt(s->p[2][2]);if(!isfinite(v)||!isfinite(a))return 0;
 out[0]=v;out[1]=a;return 1;
}
#define A4W_FRAMES 5
static const unsigned a4w_minutes[A4W_FRAMES]={1,5,15,30,60};
typedef struct {a4w_state frame[5];unsigned run,ready,updated;uint64_t last;} a4w_bank;
/* Input timestamp = completed M1 close in UTC epoch minutes. No partial bars.
 * Reset every frame on a gap. Each TF initializes at its first complete bar.
 * Ready bit identifies initialized frames; updated bit identifies this close. */
static inline int a4w_feed(a4w_bank *s,uint64_t t,double y,const double q[5],const double r[5]){
 if(!t||!isfinite(y)||(s->last&&t<=s->last))return 0;
 for(int i=0;i<5;i++)if(!isfinite(q[i])||q[i]<=0||!isfinite(r[i])||r[i]<=0)return 0;
 a4w_bank n=*s;if(!n.last||t-n.last!=1){memset(&n,0,sizeof n);}n.last=t;if(n.run<60)n.run++;n.updated=0;
 for(int i=0;i<5;i++){unsigned dt=a4w_minutes[i],bit=1u<<i;if(t%dt||n.run<dt)continue;
  if(n.ready&bit){if(!a4w_update(&n.frame[i],y,dt,q[i],r[i]))return 0;}else{if(!a4w_init(&n.frame[i],y,r[i]))return 0;n.ready|=bit;}n.updated|=bit;
 }*s=n;return 1;
}
#endif
