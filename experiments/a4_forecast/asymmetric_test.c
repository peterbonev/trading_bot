#include "asymmetric.h"
#include <assert.h>
#include <stdio.h>
#define CLOSE(a,b) assert(fabs((a)-(b))<1e-10*fmax(1.,fabs((double)(b))))
int main(void){
 double p,n,a,b,x,y;
 /* GJR with gamma=0 is ordinary GARCH. */
 assert(a4_gjr(4,2,.4,.1,.8,0,30,&p,&a));CLOSE(p,4);CLOSE(a,4);
 assert(a4_gjr(4,-2,.2,.1,.8,.1,30,&n,&b));assert(a4_gjr(4,2,.2,.1,.8,.1,30,&p,&a));assert(n>p&&b>a);
 assert(a4_gjr(4,-2,.4,.2,.7,-.1,30,&n,&b));assert(a4_gjr(4,2,.4,.2,.7,-.1,30,&p,&a));assert(n<p&&b<a);
 assert(a4_egarch(4,2,log(4),.15,.9,-.2,30,&p,&a));assert(a4_egarch(4,-2,log(4),.15,.9,-.2,30,&n,&b));assert(n>p&&b>a);
 assert(a4_egarch(4,2,log(4),0,.9,0,60,&p,&a));CLOSE(p,4);CLOSE(a,4);
 assert(a4_egarch(4,2,log(4),.15,.9,.2,1,&p,&a));CLOSE(p,a);
 assert(a4_egarch(4,2,log(4),.15,.9,.2,2,&p,&a));CLOSE(a,(p+exp(log(4)+.9*(log(p)-log(4))+a4_eg_mgf(.15,.2)))/2);
 CLOSE(a4_eg_mgf(0,.3),.045);CLOSE(a4_eg_mgf(0,0),0);
 /* Compare exact expectation to deterministic Gaussian numerical integration. */
 double integ=0;for(int i=-10000;i<=10000;i++){double z=i*.001;integ+=exp(.15*(fabs(z)-A4_ABS_NORMAL_MEAN)+.2*z-.5*z*z)*.001/sqrt(2*acos(-1));}
 assert(fabs(log(integ)-a4_eg_mgf(.15,.2))<1e-7);
 x=123;y=456;assert(!a4_gjr(4,2,.4,.1,.9,.1,30,&x,&y));assert(!a4_gjr(4,2,.4,.1,.8,-.2,30,&x,&y));assert(!a4_egarch(4,NAN,0,.1,.9,.1,30,&x,&y));assert(!a4_egarch(4,2,0,.1,1,.1,30,&x,&y));assert(!a4_egarch(4,2,0,.1,.9,.1,0,&x,&y));assert(x==123&&y==456);
 puts("A4.13A.146 asymmetric kernel checks PASS");return 0;
}
