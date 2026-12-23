import sys,re
tr=[l.split(" ",2) for l in open(sys.argv[1])]; sm=[(int(l.split()[0]),l.strip()) for l in open(sys.argv[2])]
g={}
for t,p,n in tr: g.setdefault(p,[]).append((int(t),n.strip()))
slow=0
for p,ev in g.items():
    m=re.search(r"born=(\d+)",ev[0][1]); b=int(m.group(1)); tot=ev[-1][0]-b
    print(p,"total",tot," ".join("%s+%d"%(n.split()[0],t-b) for t,n in ev))
    if tot>2500:
        for t,l in sm:
            if b-4000<=t<=ev[-1][0]+1500: print("      ",l[7:])
