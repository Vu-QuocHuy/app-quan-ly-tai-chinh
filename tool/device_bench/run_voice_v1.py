"""Run the three V1 variants on one USB Android phone. Launch from repo root."""
import csv, hashlib, json, math, os, shutil, statistics, subprocess, sys, time, zipfile
from pathlib import Path
from prepare_voice_v1 import root, labels, read, words, align

package = "vn.hoadoninsight.hoadon_insight.dev.voicebench"
remote = f"/sdcard/Android/data/{package}/files/voice_v1"
apk = root / "voice-v1.apk"
adb = shutil.which("adb") or str(Path.home() / "Android/Sdk/platform-tools/adb")
variants = ("V1", "V2", "V3")


def command(*args, capture=True):
    return subprocess.run([adb, *args], check=True, text=True,
                          stdout=subprocess.PIPE if capture else None).stdout


def check_apk():
    hashes = {}
    with zipfile.ZipFile(apk) as z:
        for path in [*sorted((root/"assets").rglob("*.onnx")),
                     Path("android/app/src/main/assets/voice/silero_vad.onnx"),
                     Path("android/app/src/main/assets/voice/tokens.txt")]:
            name = path.name
            prefix = "bench_models/voice/" if "fp32" in name else "voice/"
            digest = hashlib.sha256(z.read("assets/" + prefix + name)).hexdigest()
            if digest != hashlib.sha256(path.read_bytes()).hexdigest():
                raise ValueError(name)
            hashes[name] = digest
    if len(hashes) != 8:
        raise ValueError("Thiếu model V1")
    return hashes


def report(dest):
    data = labels()
    endpoint = {r["file"]: r for r in read(root/"endpoint.csv")}
    scores = []
    comparison = []
    for mode in variants:
        folder = dest / mode
        meta = json.loads((folder/"done.json").read_text())
        rows = [json.loads(line) for line in (folder/"voice.jsonl").read_text().splitlines()]
        by_name = {r["file"]: r for r in rows}
        if len(rows) != 2500 or by_name.keys() != data.keys():
            raise ValueError(f"{mode} thiếu hoặc trùng WAV")
        for name, ref in data.items():
            row = by_name[name]
            pred = row.get("text", "")
            errors = len(list(align(words(ref["reference"], 2), words(pred, 2))))
            row["errors"] = errors
            if mode == "V1":
                comparison.append(dict(file=name, **ref, **{k:v for k,v in endpoint[name].items() if k!="file"}))
        for item in comparison:
            r = by_name[item["file"]]
            item[mode+"_text"] = r.get("text","")
            item[mode+"_errors"] = r["errors"]
            item[mode+"_ms"] = r.get("ms")
            item[mode+"_error"] = r.get("error","")
            item[mode+"_delta"] = r["errors"] - int(item["fp32_errors" if mode=="V1" else "int8_errors"])
            if mode == "V3":
                item["changed"] = item["V2_text"] != item["V3_text"]
        for group in ["all", *sorted({r["split"] for r in data.values()}), "finance"]:
            names = [n for n,r in data.items() if group in ("all",r["split"]) or
                     (group=="finance" and r["finance"]=="True")]
            selected = [by_name[n] for n in names]
            good = [r for r in selected if "ms" in r and "error" not in r]
            if not good:
                raise ValueError(f"{mode} {group} không có kết quả hợp lệ")
            times = sorted(r["ms"] for r in good)
            rss = [r["memory"]["rssKb"] for r in good]
            errors = sum(r["errors"] for r in selected)
            total = sum(int(data[n]["words"]) for n in names)
            silence = 1500 if mode == "V3" else 2500
            key = f"stop{silence}_ms"
            waits = [int(endpoint[n][key])-int(endpoint[n]["last_active_ms"])
                     for n in names if endpoint[n][key]]
            scores.append(dict(mode=mode, group=group, clips=len(names), words=total,
                silence_ms=silence, simulated_early=sum(t<0 for t in waits),
                simulated_no_stop=len(names)-len(waits),
                simulated_wait_p50_ms=statistics.median([t for t in waits if t>=0]) if any(t>=0 for t in waits) else "",
                errors=errors, score=round(100*(1-errors/total),4),
                failed=len(selected)-len(good), empty=sum(not r["text"] for r in good),
                init_with_copy_ms=meta["initMs"], mean_ms=statistics.mean(times),
                p50_ms=statistics.median(times), p95_ms=times[math.ceil(.95*len(times))-1],
                rtf=sum(times)/sum(r["audioMs"] for r in good),
                rss_mean_kb=statistics.mean(rss), rss_max_sample_kb=max(rss),
                process_peak_kb=meta["end"]["peakRssKb"] if group=="all" else "",
                temp_start=meta["start"].get("batteryTempC"), temp_end=meta["end"].get("batteryTempC")))
    for filename, table in [("summary.csv",scores),("comparison.csv",comparison)]:
        with (dest/filename).open("w",encoding="utf-8-sig",newline="") as f:
            writer=csv.DictWriter(f,fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
    for r in scores:
        if r["group"]=="all":
            print(r)
    print("V2/V3 khác transcript:",sum(r["changed"] for r in comparison))
    shutil.make_archive(str(dest),"zip",dest)
    print(dest.resolve())


def phase_rows(folder, names):
    meta = json.loads((folder/"done.json").read_text())
    rows = [json.loads(x) for x in (folder/"voice.jsonl").read_text().splitlines()]
    by_file = {r["file"]: r for r in rows}
    if len(rows) != len(names) or by_file.keys() != set(names):
        raise ValueError(f"{folder} thiếu hoặc trùng WAV")
    return meta, by_file


def save_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def fast_report(dest, data, baseline, offline="V4"):
    reference="V3" if offline=="V4" else "V4"
    summary, details = [], []
    for mode in (offline, "Live"):
        if not (dest/mode/"done.json").exists():
            continue
        names = [n for n,r in data.items() if mode==offline or r["split"]=="finvoice_test"]
        meta, rows = phase_rows(dest/mode,names)
        timings = ["ms","parseMs","vadMs","fbankMs","encoderMs","decoderMs","joinerMs"]
        if mode=="Live":
            timings += ["postStopMs","responseMs"]
        for name,r in rows.items():
            ref = data[name]
            text = r.get("text","")
            r["errors"] = len(list(align(words(ref["reference"],2),words(text,2))))
            r["changed"] = text != baseline[name]["text"]
            details.append(dict(mode=mode,file=name,path=ref["path"],split=ref["split"],
                reference=ref["reference"],**{reference:baseline[name]["text"],reference+"_ms":baseline[name]["ms"]},text=text,
                errors=r["errors"],changed=r["changed"],error=r.get("error",""),
                early=r.get("early"),noStop=r.get("noStop"),rssKb=r["memory"].get("rssKb"),
                **{k:r.get(k) for k in timings[:7]+["postStopMs","responseMs"]}))
        groups = ["all",*sorted({data[n]["split"] for n in names}),"finance"] if mode==offline else ["finvoice_test"]
        for group in groups:
            keys=[n for n in names if group in ("all",data[n]["split"]) or
                  (group=="finance" and data[n]["finance"]=="True")]
            batch=[rows[n] for n in keys]
            valid=[r for r in batch if "error" not in r]
            total=sum(int(data[n]["words"]) for n in keys)
            errors=sum(r["errors"] for r in batch)
            line=dict(mode=mode, group=group, layout=meta["layout"], clips=len(batch),
                      failed=len(batch)-len(valid),empty=sum(not r["text"] for r in valid),
                      changed=sum(r["changed"] for r in batch),errors=errors,words=total,
                      score=100*(1-errors/total),early=sum(bool(r.get("early")) for r in valid),
                      noStop=sum(bool(r.get("noStop")) for r in valid),
                      initMs=meta["initMs"],peakKb=meta["end"].get("peakRssKb"),
                      tempStart=meta["start"].get("batteryTempC"),tempEnd=meta["end"].get("batteryTempC"))
            if valid:
                line["rssKb"]=statistics.mean(r["memory"]["rssKb"] for r in valid)
                if offline!="V4":
                    line["pssKb"]=statistics.mean(r["memory"]["pssKb"] for r in valid)
                    line["cpuMs"]=statistics.mean(r["cpuMs"] for r in valid)
                if mode==offline:
                    line["rtf"]=sum(r["ms"] for r in valid)/sum(r["audioMs"] for r in valid)
                    line["gainVs"+reference+"Pct"]=100*(1-sum(r["ms"] for r in valid)/sum(baseline[r["file"]]["ms"] for r in valid))
            for field in timings:
                values=sorted(r[field] for r in valid if field!="responseMs" or not (r["early"] or r["noStop"]))
                if values:
                    line[field+"_mean"]=statistics.mean(values)
                    line[field+"_p50"]=statistics.median(values)
                    line[field+"_p95"]=values[math.ceil(.95*len(values))-1]
            summary.append(line)
            if group=="all" or mode=="Live":
                print(mode,group,"score",line["score"],"changed",line["changed"],"failed",line["failed"],
                      "mean ms",line.get("ms_mean"),"response ms",line.get("responseMs_mean"))
    if not summary:
        raise ValueError("Chưa có lượt đo hoàn tất")
    for key in sorted(set().union(*(r.keys() for r in summary))):
        summary[0].setdefault(key,None)
    save_csv(dest/"summary.csv",summary)
    save_csv(dest/"comparison.csv",details)
    shutil.make_archive(str(dest),"zip",dest)
    print(dest.resolve())


def run():
    global apk
    fast = len(sys.argv)>1 and sys.argv[1]=="v4"
    if fast:
        apk=root/"voice-v4.apk"
        data=labels()
        old, baseline=phase_rows(root/"results/20261220_222432/V3",data)
        if len(sys.argv)>2:
            return fast_report(Path(sys.argv[2]),data,baseline)
        live=[n for n,r in data.items() if r["split"]=="finvoice_test"]
        tune=[]
        for split in sorted({r["split"] for r in data.values()}):
            names=[n for n,r in data.items() if r["split"]==split]
            tune.extend([names[len(names)//3],names[2*len(names)//3]])
        if len(tune)!=12 or len(live)!=108:
            raise ValueError("Sai bộ dữ liệu")
        for mode,names in [("Tune",tune),("Live",live)]:
            (root/"input"/(mode+".txt")).write_text("\n".join(names)+"\n")
        layouts=["2422","1411","1211","1421"]
        trials=[]

    if len(sys.argv)>1 and sys.argv[1]=="report":
        return report(Path(sys.argv[2]))
    hashes = check_apk()
    if fast and any(hashes.get(k) != v for k,v in old["sha256"].items()):
        raise ValueError("Model khác V3")
    if {p.name for p in (root/"input").glob("*.wav")} != labels().keys():
        raise ValueError("Bộ WAV chưa đủ")
    devices = [s.split()[0] for s in command("devices").splitlines() if s.endswith("\tdevice")
               and not s.startswith("emulator-")]
    serial = os.getenv("ANDROID_SERIAL") or (devices[0] if len(devices)==1 else "")
    if serial not in devices:
        sys.exit("Cắm một điện thoại, bật USB debugging và xác nhận ADB. Nếu có nhiều máy, đặt ANDROID_SERIAL.")
    os.environ["ANDROID_SERIAL"] = serial
    if command("shell","getprop","ro.kernel.qemu").strip()=="1":
        sys.exit("Cần điện thoại thật")
    stamp = time.strftime("%Y%m%d_%H%M%S")
    dest = root/"results"/stamp
    dest.mkdir(parents=True)
    (dest/"apk.sha256").write_text(hashlib.file_digest(apk.open("rb"),"sha256").hexdigest())
    command("install","-r",str(apk),capture=False)

    def launch(mode, token=stamp, layout=None):
        command("shell","am","force-stop",package)
        result=command("shell","am","start","-W","-n",package+"/vn.hoadoninsight.hoadon_insight.VoiceBenchActivity",
                       "--es","mode",mode,"--es","run",token,*(["--es","threads",layout] if layout else []))
        if "Error" in result or "Exception" in result:
            raise RuntimeError(result)

    launch("ready")
    command("push",str(root/"input"),remote+"/",capture=False)
    files=set(command("shell","ls",remote+"/input").split())
    if {n for n in files if n.endswith(".wav")} != set(labels()) or "smoke.txt" not in files:
        raise RuntimeError("Sai danh sách file trên điện thoại")
    phases = ["Tune"]*len(layouts)+["V4","Live"] if fast else ["smoke",*variants]
    for i,mode in enumerate(phases):
        token = stamp
        target = dest
        layout = None
        if mode=="Tune":
            layout=layouts[i]
            token=stamp+"_"+layout
            target=dest/layout
            target.mkdir()
        elif fast:
            eligible=[r for r in trials if r["changed"]==0]
            layout=min(eligible,key=lambda r:r["meanMs"])["layout"] if eligible else "2422"
        print(mode,layout or "",flush=True)
        launch(mode,token,layout)
        path=f"{remote}/{token}/{mode}"
        last, progress, verified = -1, time.monotonic(), False
        while True:
            time.sleep(2 if mode=="smoke" else 5)
            files=command("shell","ls",path).split()
            if "error.txt" in files:
                raise RuntimeError(command("shell","cat",path+"/error.txt"))
            if "meta.json" in files and not verified:
                meta=json.loads(command("shell","cat",path+"/meta.json"))
                precision="fp32" if mode=="V1" else "int8"
                expected={k:v for k,v in hashes.items() if precision in k or "silero" in k}
                if meta["sha256"]!=expected:
                    command("shell","am","force-stop",package)
                    raise ValueError(f"{mode} sai hash model")
                verified=True
            if "voice.jsonl" in files:
                n=int(command("shell","wc","-l",path+"/voice.jsonl").split()[0])
                if n!=last:
                    print(mode,n,flush=True)
                    last, progress=n,time.monotonic()
            if "done.json" in files and verified:
                break
            if time.monotonic()-progress>180:
                raise TimeoutError(path)
        command("pull",path,str(target),capture=False)
        if mode=="Tune":
            info,rows=phase_rows(target/mode,tune)
            if any("error" in r for r in rows.values()):
                raise RuntimeError(target)
            trials.append(dict(layout=layout,meanMs=statistics.mean(r["ms"] for r in rows.values()),
                changed=sum(r["text"]!=baseline[n]["text"] for n,r in rows.items())))
            save_csv(dest/"tuning.csv",trials)
        elif fast:
            fast_report(dest,data,baseline)
        if mode=="smoke":
            rows=[json.loads(s) for s in (dest/mode/"voice.jsonl").read_text().splitlines()]
            if len(rows)!=2 or any(not r.get("text") for r in rows):
                raise RuntimeError(f"Kiểm tra {dest}/smoke/voice.jsonl")
    command("shell","am","force-stop",package)
    if not fast:
        report(dest)


if __name__=="__main__":
    run()
