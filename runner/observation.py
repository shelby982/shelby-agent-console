"""Check 24-hour service samples independently of the collector's final verdict."""
import json
import math
from pathlib import Path
import sys
import time


def inspect(rows,now):
    if not rows:
        raise ValueError("缺少采样")
    first=rows[0]
    start=first["start"]
    end=start+86400
    previous=start
    maximum=0
    for n,row in enumerate(rows,1):
        stamp=row["timestamp"]
        gap=stamp-previous
        if not (math.isfinite(stamp) and stamp<=now+1 and 0<=gap<455 and
                abs(row["gap"]-gap)<=0.06 and row["samples"]==n and
                row["start"]==start and row["deadline"]==end and row["pid"]==first["pid"]):
            raise ValueError(f"第 {n} 条采样不连续或不属于同一轮")
        if (row["failures"]!=0 or not all(row[k] is True for k in ("online","plugin","client","ok"))
                or row["status"]!=("PASS" if stamp>=end else "RUNNING")
                or (stamp>=end and n!=len(rows))):
            raise ValueError(f"第 {n} 条采样未通过")
        maximum=max(maximum,gap)
        previous=stamp
    if previous<end and now-previous>=455:
        raise ValueError("观察已中断")
    return dict(status="PASS" if previous>=end else "RUNNING",samples=len(rows),
                elapsed=round(previous-start),max_gap=round(maximum,1),deadline=end)


if __name__=="__main__":
    try:
        result=inspect([json.loads(line) for line in Path(sys.argv[1]).read_text().splitlines()],time.time())
    except (OSError,ValueError,IndexError,KeyError,TypeError,OverflowError) as exc:
        result=dict(status="FAIL",error=str(exc))
    print(json.dumps(result,ensure_ascii=False))
    sys.exit({"PASS":0,"FAIL":1,"RUNNING":2}[result["status"]])
