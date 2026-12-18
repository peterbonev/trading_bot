#include "symmetric.h"
#include <assert.h>
#include <math.h>
#include <stdlib.h>
#include <stdio.h>
static void zero(double *o){for(unsigned i=0;i<DSE8_OUTPUT;++i)assert(o[i]==0);}
int main(void){
 double *w=calloc(DSE8_WEIGHTS,sizeof(double)),*x=calloc(DSE8_INPUT,sizeof(double)),o[DSE8_OUTPUT];assert(w&&x);
 assert(dse8_forward(w,DSE8_WEIGHTS,x,DSE8_INPUT,o,DSE8_OUTPUT));zero(o);
 assert(!dse8_forward(NULL,DSE8_WEIGHTS,x,DSE8_INPUT,o,DSE8_OUTPUT));zero(o);
 assert(!dse8_forward(w,DSE8_WEIGHTS-1,x,DSE8_INPUT,o,DSE8_OUTPUT));zero(o);
 assert(!dse8_forward(w,DSE8_WEIGHTS,NULL,DSE8_INPUT,o,DSE8_OUTPUT));zero(o);
 assert(!dse8_forward(w,DSE8_WEIGHTS,x,DSE8_INPUT-1,o,DSE8_OUTPUT));zero(o);
 assert(!dse8_forward(w,DSE8_WEIGHTS,x,DSE8_INPUT,NULL,DSE8_OUTPUT));
 assert(!dse8_forward(w,DSE8_WEIGHTS,x,DSE8_INPUT,o,DSE8_OUTPUT-1));
 x[0]=NAN;assert(!dse8_forward(w,DSE8_WEIGHTS,x,DSE8_INPUT,o,DSE8_OUTPUT));zero(o);x[0]=0;
 w[DSE8_WEIGHTS-1]=INFINITY;assert(!dse8_forward(w,DSE8_WEIGHTS,x,DSE8_INPUT,o,DSE8_OUTPUT));zero(o);w[DSE8_WEIGHTS-1]=0;
 x[0]=1e308;w[0]=1e308;assert(!dse8_forward(w,DSE8_WEIGHTS,x,DSE8_INPUT,o,DSE8_OUTPUT));zero(o);
 free(w);free(x);puts("zero model PASS, 9 invalid cases PASS");return 0;
}
