"""Validate one qualifying configuration on the 2,500 original WAVs."""
import hashlib, json, os, re, sys, time
from memory_voice_v5 import v, data

screen = v.root/"memory"/sys.argv[1]
mode = sys.argv[2]
assert mode in ("V5A","V5B","V5C")
assert any(r["mode"]==mode and r["pass"]=="True" for r in v.read(screen/"summary.csv"))
dest = screen/"full"
dest.mkdir(exist_ok=True)
v.apk = v.root/"voice-v5-full.apk"
hashes = v.check_apk()
os.environ["ANDROID_SERIAL"]="4d19921a"
cmd=v.command
def launch():
    assert cmd("shell","getprop","ro.product.model").strip()=="220333QPG"
    assert set(data)<=set(cmd("shell","ls",v.remote+"/input").split())
    cmd("install","-r",str(v.apk),capture=False)
    (dest/"apk.sha256").write_text(hashlib.file_digest(v.apk.open("rb"),"sha256").hexdigest())
    token=time.strftime("%Y%m%d_%H%M%S")
    cmd("shell","am","force-stop",v.package)
    cmd("shell","am","start","-n",v.package+"/vn.hoadoninsight.hoadon_insight.VoiceBenchActivity",
        "--es","mode",mode,"--es","run",token,"--es","threads","2422","--ez","full","true")
    (dest/"token").write_text(token)

if not (dest/"done.report").exists():
    if not (dest/"token").exists():
        launch()
    token=(dest/"token").read_text()
    assert re.fullmatch(r"[0-9_]+",token)
    path=f"{v.remote}/{token}/{mode}"
    print(path,flush=True)
    last, tick=-1,time.monotonic()
    while True:
        time.sleep(5)
        files=cmd("shell",f"if [ -d {path} ]; then ls {path}; fi").split()
        if "error.txt" in files:
            raise RuntimeError(cmd("shell","cat",path+"/error.txt"))
        if "voice.jsonl" in files:
            n=int(cmd("shell","wc","-l",path+"/voice.jsonl").split()[0])
            if n!=last:
                last,tick=n,time.monotonic()
                print(mode,n,flush=True)
        if "done.json" in files:
            break
        if time.monotonic()-tick>180:
            raise TimeoutError(path)
    cmd("pull",path,str(dest))
    cmd("shell","am","force-stop",v.package)
    (dest/"done.report").touch()
meta,rows=v.phase_rows(dest/mode,data)
assert meta["layout"]=="2422" and meta["sha256"]=={k:h for k,h in hashes.items() if "int8" in k or "silero" in k}
baseline=v.phase_rows(v.root/"results/20261221_121111/V4",data)[1]
v.fast_report(dest,data,baseline,offline=mode)
