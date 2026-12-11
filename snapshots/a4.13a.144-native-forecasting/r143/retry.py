"""Bounded recovery controller for the local fixture. No endpoint or authentication code."""
from time import sleep

def retry_allowed(code,output,attempt,max_attempts):
    if (type(code) is not int or code!=75 or not isinstance(output,str) or len(output)>65536 or
        type(attempt) is not int or type(max_attempts) is not int or not 1<=attempt<max_attempts<=3):
        return False
    lines=output.splitlines()
    fields={'FIX_RETRY_ELIGIBLE':'1','UNRESOLVED':'0','RECONCILIATION_COMPLETE':'false','EXECUTION_ENABLED':'false','FIX_READ_ONLY':'HOLD'}
    for field,value in fields.items():
        if [x for x in lines if x==field or x.startswith(field+' ')]!=[field+' '+value]:return False
    return lines.count('FIX_LOCAL_LOGOUT_STALE_PASS')==1

def run_recovery(attempt_fn,max_attempts=3,wait=sleep):
    if type(max_attempts) is not int or not 1<=max_attempts<=3:raise ValueError('attempt limit')
    results=[]
    for number in range(1,max_attempts+1):
        result=attempt_fn(number)
        results.append(result)
        process=result[0]
        if not retry_allowed(process.returncode,process.stdout,number,max_attempts):break
        # Default 30, 60 seconds; fixture injects a test clock.
        wait(30*2**(number-1))
    return results
