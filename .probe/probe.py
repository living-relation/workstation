import json,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
R=Path(__file__).resolve().parents[1]; G=R/"context/claude/context-guard.ps1"
SH=shutil.which("powershell"); T=Path(tempfile.mkdtemp())
(T/"tmp").mkdir();(T/".claude").mkdir()
env=dict(os.environ,USERPROFILE=str(T),HOME=str(T),TEMP=str(T/"tmp"),TMP=str(T/"tmp"),CLAUDE_CONFIG_DIR=str(T/".claude"))
def tr(name,big):
    u=json.dumps({"type":"assistant","message":{"usage":{"input_tokens":1,"cache_creation_input_tokens":0,"cache_read_input_tokens":899999}}})
    b=json.dumps({"type":"user","message":{"content":"x"*2_000_000}})
    p=T/name; p.write_text("\n".join([b]*big+[u]+[b]*(1 if big else 0))+"\n",encoding="utf-8"); return p
n=[0]
def run(label,args,payload=None,e=env,times=6):
    o=[]
    for _ in range(times):
        n[0]+=1
        if payload: payload["session_id"]="s%d"%n[0]
        t=time.monotonic(); r=subprocess.run([SH,"-NoProfile","-ExecutionPolicy","Bypass"]+args,input=json.dumps(payload or {}),capture_output=True,text=True,env=e); o.append("%.2f%s"%(time.monotonic()-t,"*" if "PRESSURE" in r.stdout else ""))
    print("%-34s %s"%(label," ".join(o)),flush=True)
def all_():
    big,small=tr("big.jsonl",8),tr("small.jsonl",0)
    run("guard big (fresh file)",["-File",str(G),"-Mode","stop"],{"transcript_path":str(big)})
    run("bare powershell",["-Command","exit"])
    run("guard small",["-File",str(G),"-Mode","stop"],{"transcript_path":str(small)})
    run("guard big",["-File",str(G),"-Mode","stop"],{"transcript_path":str(big)})
    run("guard big, real profile env",["-File",str(G),"-Mode","stop"],{"transcript_path":str(big)},dict(os.environ,CLAUDE_CONFIG_DIR=str(T/".claude")))
    for _ in range(2):
        r=subprocess.run([SH,"-NoProfile","-ExecutionPolicy","Bypass","-File",str(R/".probe/steps.ps1"),str(big)],capture_output=True,text=True,env=env); print(r.stdout+r.stderr,flush=True)
print("cpus",os.cpu_count()); all_()
print("---- with every CPU busy")
L=[subprocess.Popen([sys.executable,"-c","while 1: pass"]) for _ in range(2*os.cpu_count())]
all_()
for p in L: p.kill()
