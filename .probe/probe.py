import json,os,shutil,subprocess,sys,tempfile,time
from pathlib import Path
R=Path(__file__).resolve().parents[1]; F=str(R/".probe/fine.ps1"); G=str(R/"context/claude/context-guard.ps1")
SH=shutil.which("powershell"); T=Path(tempfile.mkdtemp())
base=dict(os.environ)
def go(label,env,args=(),times=1):
    for _ in range(times):
        t=time.monotonic(); r=subprocess.run([SH,"-NoProfile","-ExecutionPolicy","Bypass","-File",F,*args],input="{}",capture_output=True,text=True,env=env)
        print("%-38s %6.2f s  %s %s"%(label,time.monotonic()-t,r.stdout.strip(),r.stderr.strip()[:200]),flush=True)
def fresh(**k):
    d=Path(tempfile.mkdtemp(dir=T)); (d/"p").mkdir(); (d/"l").mkdir()
    return dict(base,LOCALAPPDATA=str(d/"l"),USERPROFILE=str(d/"p"),**k)
print(subprocess.run([SH,"-NoProfile","-Command","$env:PSModulePath; (Get-Module -ListAvailable | Measure-Object).Count; Get-ChildItem $env:LOCALAPPDATA\\Microsoft\\Windows\\PowerShell | Out-String; try { Get-MpComputerStatus | Select RealTimeProtectionEnabled,AMServiceEnabled | Out-String } catch {$_}"] if len(sys.argv)>1 else [SH,"-NoProfile","-Command","$env:PSModulePath; Get-ChildItem $env:LOCALAPPDATA\\Microsoft\\Windows\\PowerShell | Out-String"],capture_output=True,text=True).stdout,flush=True)
go("first in VM",base); go("then",base,times=2)
for i in range(3):
    e=fresh(); go("empty LOCALAPPDATA, first",e); go("   same, second",e)
for i in range(3):
    e=fresh(); go("empty LOCALAPPDATA, PSModulePath fix",e,["-Fix","path"]); go("   same, second",e,["-Fix","path"])
for i in range(3):
    e=fresh(); go("empty LOCALAPPDATA, import fix",e,["-Fix","import"])
e=dict(base); e.pop("LOCALAPPDATA"); go("no LOCALAPPDATA",e,times=2)
go("own LOCALAPPDATA again",base,times=2)
pw=[p for p in base.get("PSModulePath","").split(";") if "PowerShell\\7" not in p]
go("PSModulePath without pwsh 7 folders",dict(base,PSModulePath=";".join(pw)),times=2)
print("PSModulePath from parent:",base.get("PSModulePath"))
