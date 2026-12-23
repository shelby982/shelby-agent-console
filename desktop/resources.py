"""Conservative admission limits for background work; never kill interactive apps."""
import os
import re
import subprocess
import sys


def pressure():
    if os.getloadavg()[0] > (os.cpu_count() or 1)*1.5:
        return "CPU 负载较高"
    if sys.platform=="darwin":
        try:
            result=subprocess.check_output(["/usr/bin/vm_stat"],timeout=3,text=True)
            page=int(re.search(r"page size of (\d+)",result)[1])
            pages=sum(int(n) for n in re.findall(r"Pages (?:free|inactive|speculative):\s+(\d+)",result))
            if pages*page<512*1024*1024:
                return "可用内存不足"
        except (OSError,subprocess.SubprocessError,TypeError):
            return "内存状态不可用"
    return ""


def idle_seconds():
    if sys.platform != "darwin":
        return None
    try:
        raw=subprocess.check_output(["/usr/sbin/ioreg","-c","IOHIDSystem","-r","-d","1"],timeout=3,text=True)
        return int(re.search(r'"HIDIdleTime"\s*=\s*(\d+)',raw)[1]) / 1e9
    except (OSError,subprocess.SubprocessError,TypeError):
        return None
