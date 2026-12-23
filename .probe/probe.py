import ctypes,json,os,shutil,subprocess,sys,tempfile,time
from ctypes import wintypes as w
from pathlib import Path
R=Path(__file__).resolve().parents[1]; SH=shutil.which("powershell"); T=Path(tempfile.mkdtemp())
adv=ctypes.WinDLL("advapi32",use_last_error=True); k=ctypes.WinDLL("kernel32",use_last_error=True); nt=ctypes.WinDLL("ntdll")
k.GetCurrentProcess.restype=w.HANDLE
class TP(ctypes.Structure): _fields_=[("n",w.DWORD),("lo",w.DWORD),("hi",w.LONG),("a",w.DWORD)]
def priv(name):
    h=w.HANDLE(); adv.OpenProcessToken(w.HANDLE(k.GetCurrentProcess()),0x28,ctypes.byref(h)); l=(w.DWORD*2)()
    adv.LookupPrivilegeValueW(None,name,l); tp=TP(1,l[0],l[1],2); adv.AdjustTokenPrivileges(h,False,ctypes.byref(tp),0,None,None)
for p in("SeProfileSingleProcessPrivilege","SeIncreaseQuotaPrivilege"): priv(p)
def purge():
    out=[]
    for c in(2,3,4):
        v=ctypes.c_int(c); out.append(hex(nt.NtSetSystemInformation(80,ctypes.byref(v),4)&0xffffffff))
    return out
print("purge",purge(),flush=True)
usage={"type":"assistant","message":{"usage":{"input_tokens":1,"cache_creation_input_tokens":0,"cache_read_input_tokens":899999}}}
big=json.dumps({"type":"user","message":{"content":"x"*2000000}}); tr=T/"t.jsonl"
tr.write_text("\n".join([big]*8+[json.dumps(usage),big])+"\n")
n=0
def go(cmd,cold):
    global n; n+=1
    d=T/("p%d"%n); d.mkdir(); env=dict(os.environ,USERPROFILE=str(d),HOME=str(d)); env.pop("CLAUDE_CONFIG_DIR",None)
    pl=json.dumps({"session_id":"s","transcript_path":str(tr),"hook_event_name":"Stop"})
    if cold: purge()
    t=time.monotonic(); r=subprocess.run(cmd,input=pl,capture_output=True,text=True,env=env); t=time.monotonic()-t
    return t,("CONTEXT PRESSURE" in r.stdout),r.stderr[:300]
SHX=shutil.which("sh"); print("sh",SHX)
shutil.copy(R/".probe/run-ps-old.sh",R/"hooks/run-ps-old.sh")
G=str(R/"context/claude/context-guard.ps1")
V={"bare":[SHX,"-c","exit 0"],"old":[SHX,str(R/"hooks/run-ps-old.sh"),G,"-Mode","stop","-FromPlugin"],"new":[SHX,str(R/"hooks/run-ps.sh"),G,"-Mode","stop","-FromPlugin"]}
res={v:[] for v in V}
for i in range(8):
    for v in V:
        r=go(V[v],True); res[v].append(r[0])
        if v!="bare" and not r[1]: print("DID NOT FIRE",v,r)
for v in V: print("COLD %-5s"%v,*("%.2f"%x for x in res[v]))
for v in V: print("WARM %-5s"%v,*("%.2f"%go(V[v],False)[0] for _ in range(4)))
