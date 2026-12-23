"""Serialize access to the single logged-in macOS Doubao desktop."""
import fcntl
import re
import subprocess
from pathlib import Path


def ask(prompt, check):
    if len(prompt)>12000 or re.search(r'禁止外发|禁止分享|不得外发|保密|涉密|敏感|隐私|BEGIN .*PRIVATE KEY|sk-[\w-]{16,}|(?:api[_-]?key|password|token)\s*[:=]',prompt,re.I):
        raise ValueError('内容较长或可能含敏感资料，请人工检查')
    guard=Path.home()/'.config/agentctl/doubao.lock'
    with guard.open('a') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX)
        check()
        subprocess.run(['/usr/bin/open','-b','com.bot.pc.doubao'],check=True,timeout=10)
        proc=subprocess.run(['/usr/bin/swift',str(Path(__file__).with_suffix('.swift'))],
                            input=prompt,text=True,capture_output=True,timeout=180,cwd='/')
    if proc.returncode or not proc.stdout.strip():
        raise ValueError(proc.stderr.strip()[:160] or '豆包未返回文本')
    return proc.stdout.strip()
