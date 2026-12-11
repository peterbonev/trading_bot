"""Pure Fibonacci stage functions extracted unchanged from R121."""
def stage(price,pivot,new_direction):
 if new_direction not in (-1,1):raise ValueError('invalid direction')
 line=pivot[2] if new_direction==1 else pivot[3]
 return sum(int(new_direction*(price-x)>=0) for x in line)

def sustained_stage(path,pivot,new_direction):
 if len(path)<3:raise ValueError('need three closes')
 return min(stage(p,pivot,new_direction) for p in path[-3:])
