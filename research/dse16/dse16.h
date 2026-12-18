#ifndef DSE16_H
#define DSE16_H
#include "guard.h"
#include <stddef.h>
#define DSE16_EXPERTS 10
#define DSE16_HEADS 16
/* All-or-nothing evidence gate for the existing orchestrator. Outputs are
 * prepared-research-ABI logits, not native TB_ME2. No order authority. */
typedef enum { DSE16_INVALID=0, DSE16_DISASTER=1, DSE16_ECONOMIC=2, DSE16_CLEAR=3 } dse16_reason;
dse16_reason dse16_evaluate(const double *outputs,size_t n,const double *thresholds,size_t nt,unsigned side,double floor);
permit dse16_prepare(const guard *g,intent action,bool proposal_valid,const double *outputs,size_t n,const double *thresholds,size_t nt,unsigned side,double floor);
/* Contiguous ten-expert bank, same prepared x for all experts. */
dse16_reason dse16_bank_evaluate(const double *bank,size_t count,const double *x,size_t nx,const double *thresholds,size_t nt,unsigned side,double floor);
permit dse16_bank_prepare(const guard *g,intent action,bool proposal_valid,const double *bank,size_t count,const double *x,size_t nx,const double *thresholds,size_t nt,unsigned side,double floor);
#endif
