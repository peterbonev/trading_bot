/* NN.3I: chronological, train-only unresolved candidate sample assembler.
 * Supply NN.3H evidence function and frozen policy. Inputs must be reviewed
 * causal feature/label joins; this is not corpus certification or fitting.
 * Labels are separate from predictors and never used to route their own row. */
function unresolvedFold(rows,policy,evidence,freezeBefore){
 if(!Array.isArray(rows)||!Number.isSafeInteger(freezeBefore)||freezeBefore<=0||typeof evidence!=="function")throw Error("fold");
 let prior=-1;const bank=[],samples=[],audit={positive:0,negative:0,unresolved:0,ineligible:0,purged:0};
 for(const r of rows){
 if(!Number.isSafeInteger(r.origin)||r.origin<=prior||!Number.isSafeInteger(r.settled)||r.settled<=r.origin||r.partition!=="train"||!Array.isArray(r.mask)||r.mask.length!==129||!r.mask.every(v=>typeof v==="boolean")||!Array.isArray(r.cube)||r.cube.length!==128||!Array.isArray(r.x)||!r.x.length||!r.x.every(Number.isFinite))throw Error("row");
 prior=r.origin;if(r.settled>=freezeBefore){audit.purged++;continue}
 for(let j=0;j<128;j++){
 if(!r.mask[j+1]){audit.ineligible++;continue}
 const e=evidence(bank,r,j,policy);
 if(e.state==="POSITIVE"){audit.positive++;continue}
 if(e.state==="NEGATIVE"){audit.negative++;continue}
 if(e.state!=="UNRESOLVED")throw Error("state");
 const c=r.cube[j];if(!c||!Number.isFinite(c[0])||!Number.isFinite(c[1])||c[0]>c[1])throw Error("label");
 audit.unresolved++;samples.push({origin:r.origin,settled:r.settled,scope:r.scope,schema:r.schema,regime:r.regime,candidate:j,x:r.x.slice(),lower:c[0],upper:c[1]});
 }
 bank.push(r);
 }
 return {samples,audit,fitEnd:freezeBefore,trainingOnly:true};
}
if(typeof module!=='undefined')module.exports={unresolvedFold};
