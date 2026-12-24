"""Report equal-weight six-corpus paired differences, with block as experimental unit."""
import json, sys, itertools, statistics, math, shutil
from pathlib import Path
from run_voice_v1 import phase_rows, save_csv, labels

dest=Path(sys.argv[1])
plan=json.loads((dest/"plan.json").read_text())
data=labels()
clips=[]
sessions=[]
for i,(names,order) in enumerate(zip(plan["blocks"],plan["orders"])):
    for layout in order:
        meta, rows=phase_rows(dest/str(i)/layout/"Tune", names)
        assert meta["layout"]==layout and not any("error" in r for r in rows.values())
        sessions.append(dict(block=i, layout=layout, first=order[0], init=meta["initMs"],
                             startC=meta["start"]["batteryTempC"], endC=meta["end"]["batteryTempC"],
                             peakMiB=meta["end"]["peakRssKb"]/1024))
        for name in names:
            r=rows[name]
            clips.append(dict(block=i, layout=layout, first=order[0], file=name,
                              split=data[name]["split"], rssMiB=r["memory"]["rssKb"]/1024,
                              **{k:r[k] for k in ("ms","audioMs","vadMs","fbankMs","encoderMs","decoderMs","joinerMs","text")}))
assert len(clips)==240 and len(set(r["file"] for r in clips))==120
save_csv(dest/"clips.csv",clips)
save_csv(dest/"sessions.csv",sessions)
a,b="1421","2422"
mean=statistics.mean
summary=[]
for k in ["ms","vadMs","joinerMs","fbankMs","encoderMs","decoderMs","rssMiB","peakMiB","init"]:
    table=sessions if k in ("peakMiB","init") else clips
    x,y=[[mean(r[k] for r in table if r["block"]==i and r["layout"]==layout)
          for i in range(10)] for layout in (a,b)]
    delta=[j-i for i,j in zip(x,y)]
    margin=2.262157*statistics.stdev(delta)/math.sqrt(10)
    result=dict(metric=k,A=mean(x),B=mean(y),B_minus_A=mean(delta),pct=100*mean(delta)/mean(x),
                low95=mean(delta)-margin,high95=mean(delta)+margin,B_lower=sum(d<0 for d in delta),
                Afirst=mean(d for d,o in zip(delta,plan["orders"]) if o[0]==a),
                Bfirst=mean(d for d,o in zip(delta,plan["orders"]) if o[0]==b))
    summary.append(result)
    print(k,*[round(v,3) for v in list(result.values())[1:]])
    if k=="ms":
        signs=[d if o[0]==a else -d for d,o in zip(delta,plan["orders"])]
        stats=[mean(v if i in inds else -v for i,v in enumerate(signs)) for inds in itertools.combinations(range(10),5)]
        print("Exact balanced two-sided p",sum(abs(v)>=abs(mean(delta))-1e-9 for v in stats)/len(stats))
save_csv(dest/"summary.csv",summary)
u,v=[{r["file"]:r for r in clips if r["layout"]==layout} for layout in (a,b)]
print("changed",sum(u[n]["text"]!=v[n]["text"] for n in u),"empty",sum(not r["text"] for r in clips))
for layout in (a,b):
    times=sorted(r["ms"] for r in clips if r["layout"]==layout)
    print(layout,"p50 p95",statistics.median(times),times[113])
print("battery temp",min(r["startC"] for r in sessions),max(r["endC"] for r in sessions))
shutil.make_archive(str(dest),"zip",dest)
