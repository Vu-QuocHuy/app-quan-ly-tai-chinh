"""Paired V4 trial on the same installed APK. Run from repo root."""
import json, random, time, sys
from run_voice_v1 import root, remote, package, command, labels, phase_rows

old = root/"results/20261221_121111"
data = labels()
prior, baseline = phase_rows(old/"V4",data)
seed = 20261221
rng = random.Random(seed)
exclude = set((root/"input/Tune.txt").read_text().splitlines())
blocks = [[] for _ in range(10)]
for split in sorted({r["split"] for r in data.values()}):
    pool = [n for n,r in data.items() if r["split"]==split and n not in exclude]
    for i,n in enumerate(rng.sample(pool,20)):
        blocks[i//2].append(n)
orders = [["1421","2422"],["2422","1421"]]*5
rng.shuffle(orders)
for names in blocks:
    rng.shuffle(names)
assert len(set(sum(blocks,[])))==120
stamp = sys.argv[1] if len(sys.argv)>1 else time.strftime("%Y%m%d_%H%M%S")
dest = root/"paired"/stamp
dest.mkdir(exist_ok=True,parents=True)
print(dest,flush=True)
plan = dest/"plan.json"
spec = dict(seed=seed,blocks=blocks,orders=orders)
if plan.exists():
    assert json.loads(plan.read_text())==spec
else:
    plan.write_text(json.dumps(spec,indent=2))
target = remote+"/input/Tune.txt"
original = dest/"original.txt"
if not original.exists():
    original.write_text(command("shell","cat",target))
assert set(original.read_text().splitlines())==exclude
try:
    for i,(names,order) in enumerate(zip(blocks,orders)):
        selection = dest/f"block{i}.txt"
        selection.write_text("\n".join(names)+"\n")
        command("push",str(selection),target)
        for layout in order:
            folder=dest/str(i)/layout
            folder.mkdir(parents=True,exist_ok=True)
            if not (folder/"Tune/done.json").exists():
                token=f"{stamp}_{i}_{layout}_{time.time_ns()}"
                path=f"{remote}/{token}/Tune"
                command("shell","am","force-stop",package)
                command("shell","am","start","-n",package+"/vn.hoadoninsight.hoadon_insight.VoiceBenchActivity",
                        "--es","mode","Tune","--es","run",token,"--es","threads",layout)
                for _ in range(90):
                    time.sleep(1.5)
                    files=command("shell",f"if [ -d {path} ]; then ls {path}; fi").split()
                    if "error.txt" in files:
                        raise RuntimeError(command("shell","cat",path+"/error.txt"))
                    if "done.json" in files:
                        break
                else:
                    raise TimeoutError(path)
                command("pull",path,str(folder))
            meta,rows=phase_rows(folder/"Tune",names)
            assert meta["layout"]==layout and meta["sha256"]==prior["sha256"]
            assert not any("error" in r for r in rows.values())
            print(i+1,layout,round(sum(r["ms"] for r in rows.values())/12,2),
                  meta["end"]["batteryTempC"],sum(r["text"]!=baseline[n]["text"] for n,r in rows.items()),flush=True)
finally:
    command("push",str(original),target)
    command("shell","am","force-stop",package)
