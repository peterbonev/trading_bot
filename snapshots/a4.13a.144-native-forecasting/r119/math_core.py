"""Pure slope calculation extracted unchanged from R119."""
import numpy as np
def slope(a):
 a=np.asarray(a,dtype=float);x=np.arange(len(a),dtype=float);x-=x.mean()
 return float(np.dot(x,a-a.mean())/np.dot(x,x))
