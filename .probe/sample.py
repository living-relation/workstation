import time,sys,psutil
out=open(sys.argv[1],"a",buffering=1)
last={}
while 1:
    t=time.time(); cur={}
    for p in psutil.process_iter(["pid","name","cpu_times"]):
        c=p.info["cpu_times"]
        if c: cur[p.info["pid"]]=(p.info["name"],c.user+c.system)
    d=sorted(((v[1]-last.get(k,(0,0))[1],v[0],k) for k,v in cur.items() if k),reverse=True)[:5]
    m=psutil.virtual_memory(); io=psutil.disk_io_counters()
    out.write("%d mem%d%% cpu%d%% io r%dMB w%dMB t%d | %s\n"%(t*1000,m.percent,psutil.cpu_percent(),io.read_bytes>>20,io.write_bytes>>20,io.read_time+io.write_time," ".join("%s:%.1f"%(n,c) for c,n,k in d if c>0.05)))
    last=cur; time.sleep(1)
