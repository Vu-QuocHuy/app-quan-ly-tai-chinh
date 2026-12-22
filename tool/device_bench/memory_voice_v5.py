"""Run 2x2 memory ablation on the fixed POCO C40 V4 paired sample."""
import hashlib, json, os, re, shutil, statistics, sys, time
from pathlib import Path
import run_voice_v1 as v

modes = ["Control", "V5A", "V5B", "V5C"]
sample = v.root/"paired/20261221_130637/plan.json"
names = sum(json.loads(sample.read_text())["blocks"], [])
assert len(names) == len(set(names)) == 120
data = v.labels()
v.apk = v.root/"voice-v5.apk"


def run(dest):
    hashes = v.check_apk()
    os.environ["ANDROID_SERIAL"] = "4d19921a"
    cmd = v.command
    if cmd("shell","getprop","ro.product.model").strip() != "220333QPG":
        raise RuntimeError("Expected POCO C40")
    dest.mkdir(parents=True,exist_ok=True)
    digest = hashlib.file_digest(v.apk.open("rb"),"sha256").hexdigest()
    marker = dest/"apk.sha256"
    if not marker.exists():
        cmd("install","-r",str(v.apk),capture=False)
        marker.write_text(digest)
    assert marker.read_text()==digest
    (dest/"memory.txt").write_text("\n".join(names)+"\n")
    cmd("push",str(dest/"memory.txt"),v.remote+"/input/memory.txt")
    remote_wavs = set(cmd("shell","ls",v.remote+"/input").split())
    for name in names:
        if name not in remote_wavs:
            cmd("push",str(v.root/"input"/name),v.remote+"/input/"+name)
    for mode in modes:
        if (dest/mode/"done.json").exists():
            v.phase_rows(dest/mode,names)
            continue
        token = dest.name+"_"+str(time.time_ns())
        path = f"{v.remote}/{token}/{mode}"
        print(mode,token,flush=True)
        cmd("shell","am","force-stop",v.package)
        cmd("shell","am","start","-n",v.package+"/vn.hoadoninsight.hoadon_insight.VoiceBenchActivity",
            "--es","mode",mode,"--es","run",token,"--es","threads","2422")
        last = -1
        for _ in range(150):
            time.sleep(3)
            files=cmd("shell",f"if [ -d {path} ]; then ls {path}; fi").split()
            if "error.txt" in files:
                raise RuntimeError(cmd("shell","cat",path+"/error.txt"))
            if "voice.jsonl" in files:
                n=int(cmd("shell","wc","-l",path+"/voice.jsonl").split()[0])
                if n!=last:
                    print(mode,n,flush=True)
                    last=n
            if "done.json" in files:
                break
        else:
            raise TimeoutError(path)
        cmd("pull",path,str(dest))
        meta,rows=v.phase_rows(dest/mode,names)
        assert meta["layout"]=="2422" and meta["mode"]==mode and list(rows)==names
        assert meta["sha256"]=={k:h for k,h in hashes.items() if "int8" in k or "silero" in k}
        if any("error" in r for r in rows.values()):
            raise RuntimeError(next(r["error"] for r in rows.values() if "error" in r))
    cmd("shell","am","force-stop",v.package)


def report(dest):
    summary, stages, clips = [], [], []
    mean = statistics.mean
    previous = v.phase_rows(v.root/"results/20261221_121111/V4",data)[1]
    for mode in modes:
        meta, rows = v.phase_rows(dest/mode,names)
        if mode == "Control":
            control=rows
        base = meta["stages"]["base"]
        for stage,m in meta["stages"].items():
            stages.append(dict(mode=mode,stage=stage,rss=m["rssKb"]/1024,pss=m["pssKb"]/1024,
                               native=m["nativeHeapKb"]/1024,deltaRSS=(m["rssKb"]-base["rssKb"])/1024,
                               deltaPSS=(m["pssKb"]-base["pssKb"])/1024))
        times=sorted(r["ms"] for r in rows.values())
        errors=words=0
        for name,row in rows.items():
            ref=v.words(data[name]["reference"],2)
            words+=len(ref)
            errors+=len(list(v.align(ref,v.words(row["text"],2))))
            clips.append(dict(mode=mode,file=name,split=data[name]["split"],ms=row["ms"],
                              cpuMs=row["cpuMs"],audioMs=row["audioMs"],changed=row["text"]!=control[name]["text"],
                              **{k.replace("Kb","MiB"):row["memory"][k]/1024 for k in ("rssKb","pssKb","nativeHeapKb")}))
        rss = mean(r["memory"]["rssKb"] for r in rows.values())/1024
        peak = meta["end"]["peakRssKb"]/1024
        pss = mean(r["memory"]["pssKb"] for r in rows.values())/1024
        line=dict(mode=mode, clips=len(rows),errors=errors,words=words,score=100*(1-errors/words),
                  changed=sum(r["text"]!=control[n]["text"] for n,r in rows.items()),
                  changedVsPrevious=sum(r["text"]!=previous[n]["text"] for n,r in rows.items()),
                  empty=sum(not r["text"] for r in rows.values()),ms=mean(times),
                  p50=statistics.median(times),p95=times[113],cpu=mean(r["cpuMs"] for r in rows.values()),
                  rss=rss,peak=peak,pss=pss,native=mean(r["memory"]["nativeHeapKb"] for r in rows.values())/1024,
                  incrementalRSS=rss-base["rssKb"]/1024,incrementalPSS=pss-base["pssKb"]/1024,
                  startC=base["batteryTempC"],endC=meta["end"]["batteryTempC"])
        first=summary[0] if summary else line
        for k in ("rss","peak","ms","pss"):
            line[k+"Pct"]=100*(line[k]/first[k]-1)
        line["pass"]=not line["changed"] and not line["empty"] and line["msPct"]<=3 and min(line["rssPct"],line["peakPct"])<=-10
        summary.append(line)
        print({k:round(x,3) if type(x)==float else x for k,x in line.items()})
    v.save_csv(dest/"summary.csv",summary)
    v.save_csv(dest/"stages.csv",stages)
    v.save_csv(dest/"clips.csv",clips)
    shutil.make_archive(str(dest),"zip",dest)


if __name__=="__main__":
    stamp = sys.argv[1] if len(sys.argv)>1 else time.strftime("%Y%m%d_%H%M%S")
    assert re.fullmatch(r"[0-9]{8}_[0-9]{6}",stamp)
    dest = v.root/"memory"/stamp
    print(dest,flush=True)
    if not all((dest/m/"done.json").exists() for m in modes):
        run(dest)
    report(dest)
