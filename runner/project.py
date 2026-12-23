"""Project-level knowledge site policy. Only fixed local validators are permitted."""
from pathlib import Path
import json,re,shutil,sys,tempfile,hashlib,runpy,subprocess
delivery=runpy.run_path(str(Path(__file__).with_name("delivery.py")))

def policy(c):
    path=c["BASE"]/"project-scope.json"
    if path.resolve()!=path:
        raise ValueError("项目范围配置不可重定向")
    if not path.exists():
        return None
    cfg=json.loads(path.read_text())
    if not isinstance(cfg,dict) or set(cfg)-{"catalog"}!={"directory","protect","type"} or cfg["type"]!="knowledge-site":
        raise ValueError("项目范围需要明确的知识站配置")
    if not isinstance(cfg["protect"],list) or not all(isinstance(s,str) and s for s in cfg["protect"]):
        raise ValueError("保护范围无效")
    directory=cfg["directory"]
    if not isinstance(directory,str) or not re.fullmatch(r"[\w-]+(?:/[\w-]+)*",directory):
        raise ValueError("开发目录必须是项目内的相对目录")
    root=c["ROOT"]/directory
    if root.resolve()!=root or not root.is_dir():
        raise ValueError("开发目录不存在或已重定向")
    if "catalog" in cfg:
        if not isinstance(cfg["catalog"],list) or not all(isinstance(x,str) and re.fullmatch(r"(?:[\w-]+/)+[\w*-]+\.[a-zA-Z0-9]+",x) and "**" not in x for x in cfg["catalog"]):
            raise ValueError("只允许明确子目录中的文件名索引")
    return cfg


def contract(c,key,cfg):
    t=json.loads((c["BASE"]/"tasks.json").read_text())[key]
    accept=t["accept"]
    intent=re.split(r"[，。；](?:参照|参考|核对|依据|结合|对照|查阅|读取)",accept.split("。")[0])[0]
    targets=sorted({re.sub(r"^(新增|更新|扩写|修改|创建|补充|编辑|完善|维护|和|及|并)+","",x)
                    for x in re.findall(r"[\w-]+\.md",intent)})
    # A standalone report precedes site generation. Export is limited to the configured PDF.
    outputs=re.findall(r"[\w-]+\.(?:html|py|pdf|md|css|js)\b",intent)
    # Only an explicit source-only contract may defer publication to another task.
    if (outputs and set(outputs)<= {"build.py","app.css","research.py","training.py"}
            and re.search(r"仅(?:修改|更新|交付)构建源(?:码|文件)",accept)
            and re.search(r"不(?:执行|进行)正式站点构建",accept)):
        return dict(profiles=[],projectScope=cfg,mode="build-source",targets=sorted(set(outputs)))
    settings=delivery["settings"](c["BASE"])
    if settings and outputs in (["synthesis.html"],[settings["pdf"]]):
        return dict(profiles=[],projectScope=cfg,mode="report-pdf" if outputs[0].endswith(".pdf") else "report-html",targets=outputs)
    if "unittest" in accept or "tests/" in accept:
        mode="tests"
    elif re.search(r"build\.py|\.(css|html|js)\b",accept) and not targets:
        mode="build"
    elif targets:
        mode="documents"
    else:
        mode="site"
    return dict(profiles=[],projectScope=cfg,mode=mode,targets=targets if mode=="documents" else [])


def files(c,root,config):
    cfg=config["projectScope"]
    sub=cfg["directory"]
    directory=root/sub
    if directory.resolve()!=directory or not directory.is_dir():
        raise ValueError("开发目录已变更")
    data=c["inventory"](directory)
    if data is None:
        raise ValueError("开发目录超过 15000 个文件")
    selected={}
    for name,value in data.items():
        if any(name==x or name.startswith(x+"/") for x in cfg["protect"]):
            continue
        if config["mode"]=="documents" and (name.endswith((".html",".svg",".png",".jpg",".zip")) or "通讯录" in name):
            continue
        selected[sub+"/"+name]=value
    if not selected or sum(v[1] for v in selected.values())>256*1024**2:
        raise ValueError("开发副本为空或超过 256 MiB，请调整开发目录")
    return selected


def preflight(c,t,config):
    if "projectScope" not in config:
        return
    selected=files(c,c["ROOT"],config)
    sub=config["projectScope"]["directory"]
    if config["mode"] in ("build","build-source","tests") and sub+"/build.py" not in selected:
        raise ValueError(t["id"]+" 缺少知识站 build.py")
    for name in config["targets"]:
        if name in config["projectScope"]["protect"]:
            raise ValueError(t["id"]+" 目标处于保护范围 "+name)
    return len(selected),sum(v[1] for v in selected.values())


def context(c,t,tasks,cfg):
    text=t["title"]+" "+t["accept"]
    def grams(s):
        return {s[i:i+2] for i in range(len(s)-1) if re.fullmatch('[一-鿿]{2}',s[i:i+2])}
    terms=grams(text)
    ranked=[]
    for k,old in tasks.items():
        if (old.get("plan")==t.get("plan") or old.get("write") or old.get("state")!="completed"
                or k in t["deps"] or not old.get("delivery") or old["delivery"].get("manual")):
            continue
        score=len(grams(old["title"])&terms)*4+len(grams(old["accept"])&terms)
        if score:
            ranked.append((score,k,old))
    msg=["知识站开发目录："+cfg["directory"]+"。先使用已验收成果和当前任务明确要求的资料。仅当缺少证据时按确切路径只读查原项目 "+str(c['ROOT'])+"，禁止遍历整个工作区，不读取无关人员资料。保护路径："+str(cfg["protect"])+"。不得写入原项目。"]
    if t["write"]:
        msg.append("执行时只在副本开发目录内写入指定交付物。文档任务仅改指定 Markdown，副本不含生成页面；构建、测试时先进入开发目录。独立审查时只读核实实际文件和验收证据。")
    if t["write"]:
        spec=contract(c,t["id"],cfg)
        if spec["mode"]=="documents" and t.get("rejected"):
            for previous in t["runs"]:
                if previous.get("verdict")!="REWORK":
                    continue
                path=c["BASE"]/previous["path"]/"result.md"
                if path.resolve()==path and path.is_file():
                    rows=[line for line in path.read_text().splitlines() if re.match(r"^\| R\d+|^\d+[.、]",line)]
                    msg.append("历史退回清单 "+previous["path"]+"，仅作复核依据，逐项核销，已解决的不要改回。\n"+"\n".join(x[:340] for x in rows)[:4500])
        if set(spec["targets"])=={"00_资料包索引.md","22_待补清单.md"}:
            proof=c["BASE"]/"history"/(t["id"]+"-before-00.md")
            if proof.is_file() and proof.resolve()==proof:
                msg.append("交接前的原始台账已只读留档在 "+str(proof)+"，查第101、109行。两份文档均写明项目根相对定位 .agentctl/history/"+proof.name+"、原行号、两项原文和确认日期待核。不可自引用，不把08号当确认依据。参照33号261–266行修正统计表全表，单列范围、一级业务、二级业务、业务能力、流程，应用统计不得填入业务层级。照录65号第9行的[现状·A] BA-02/R148 示例与 flow-a1.html 业务全景，原件无期另注。核实此前各轮缺陷并一次性复验两份文件。")
        if spec["mode"] in ("report-html","report-pdf","build"):
            msg.append("保留 synthesis.html 四节唯一锚点 scope、chains、layers、plan 和 section 正文、h2、打印样式。正式交付检查逐项比对 PDF 和网页章节正文及表格。")
        if spec["mode"]=="build-source":
            msg.append("本阶段仅交付构建源码和样式，允许写入 "+str(spec["targets"])+"。禁止修改其他源码、HTML、PDF、Markdown、索引与测试基线。Runner 在临时副本构建两次核对稳定性。正式页面仍是上一版，后续发布任务才会更新，独立审查以源码及隔离构建为准。")
            for run in reversed(t.get("runs",[])):
                if run.get("review"):continue
                folder=c["BASE"]/run["path"]
                if folder.resolve()!=folder or not folder.is_relative_to(c["BASE"]):
                    continue
                if (folder/"candidate/failure.json").is_file() and (folder/"work").is_dir():
                    old=folder/"work"/cfg["directory"]
                    live=c["ROOT"]/cfg["directory"]
                    if any(not (live/f.name).is_file() or (live/f.name).read_bytes()!=f.read_bytes()
                           for f in old.glob("*.py") if f.name not in spec["targets"]):
                        continue
                    msg.append("上轮未通过的副本仅供只读参考，核对后仅复用符合范围的源码，禁止整目录复制："+str(folder/"work"/cfg["directory"]))
                    break
        if spec["mode"]=="report-pdf":
            msg.append("本轮仅在受控副本导出指定 PDF，独立审查读取该候选，正式合入由调度器完成。可以用本地 Chrome 打印，再用 pdftotext -raw 逐节核对，禁止改网页。")
        if spec["mode"]=="tests":
            msg.append("测试仅交付 tests/ 下 .py .json .md .txt .html .csv。隔离验收会排除文件名含 token、secret、credential、password 的文件（包括 tokens.css）。若构建依赖 tokens.css，将原站公开样式文本保存在 tests/theme.txt，测试仅在临时站点中将其写成 tokens.css。修正已有测试对 tests/tokens.css 的依赖，保留全部断言。临时目录可能位于站点内，按清单复制，禁止递归复制临时目录。")
        if spec["targets"] and spec["mode"]=="documents":
            msg.append("交付与复核均应覆盖所有同类表述。涉及流程时，按图、表、案例逐条核对正常路径、异常分支和回归主线，确保前一节点的输出满足后继触发条件。涉及时限时，逐处核实来源、适用对象、起点和截止动作。独立审查应一次列全有证据的缺陷。")
            msg.append("本任务仅可交付以下文件，引用资料不修改："+str(spec["targets"]))
        if spec["mode"] in ("build","tests") and cfg.get("catalog"):
            catalog=[]
            for pattern in cfg["catalog"]:
                directory=c["ROOT"]/Path(pattern).parent
                if directory.resolve()!=directory:
                    raise ValueError("索引路径重定向")
                catalog.extend(sorted(f.relative_to(c["ROOT"]).as_posix() for f in directory.glob(Path(pattern).name)
                                      if f.is_file() and not f.is_symlink()))
            msg.append("构建外部引用只需要文件名。原工作区文件名索引（不含原件）："+json.dumps(catalog,ensure_ascii=False))
            if spec["mode"]=="build" and cfg["directory"]=="广东电网营销域梳理":
                msg.append("正式阅读页统一使用不带版本承诺的 PDF 链接。对照侧栏核对知识卡片与目标正文，按资产登记表唯一编号统计总量，区分历史章名和现行章名，保留运营预测的条件。修改生成源后重建。测试基线变更通过单独测试任务复核。")
            if spec["mode"]=="build":
                msg.append("build.py 调用 research.py 会查找副本外的工作簿和原图。先核实现有站点根目录的 JSON 索引及 research.py 的回退逻辑。已具备时直接复用，缺失时仅在允许范围内补齐。使用可移植相对链接，不得写入工作副本或临时目录绝对路径。CSS 缓存版本须改为稳定的纯数字内容摘要（例如 SHA256 前12位转十进制，兼容首页数字正则），不可依赖 app.css 修改时间。保证在仅有站点文件时也能连续两次构建、结果一致，保留所有原始资料入口。")
    for score,k,old in sorted(ranked,reverse=True)[:3]:
        path=c["BASE"]/old["delivery"]["path"]/"result.md"
        if path.resolve()!=path or not path.is_relative_to(c["BASE"]) or not path.is_file():
            continue
        lines=path.read_text().splitlines()
        best=sorted(range(len(lines)),key=lambda i:len(terms&grams(lines[i][:500])),reverse=True)[:12]
        excerpt="\n".join(lines[i][:400] for i in sorted(best))[:3200]
        msg.append(f"{k} 已验收资料节选，仅作参考。需要上下文时可只读查看 {path}\n{excerpt}")
    return "\n".join(msg)


def allowed(name,config):
    cfg=config["projectScope"]
    if not name.startswith(cfg["directory"]+"/"):
        return False
    rel=name[len(cfg["directory"])+1:]
    if any(rel==x or rel.startswith(x+"/") for x in cfg["protect"]):
        return False
    mode=config["mode"]
    if mode in ("documents","report-html","report-pdf","build-source"):
        return rel in config["targets"]
    if mode=="tests":
        return rel.startswith("tests/") and rel.endswith((".py",".json",".md",".txt",".html",".csv"))
    return "/" not in rel and (rel in ("build.py","research.py","training.py") or rel.endswith((".html",".js",".css",".md",".json")))


def publication_errors(site,pages):
    from html import unescape
    errors=[]
    for name in sorted(pages):
        raw=(site/name).read_text()
        raw=re.sub(r'<!--.*?-->|<(script|style)\b[^>]*>.*?</\1>', '',raw,flags=re.I|re.S)
        body=unescape(re.sub(r'<[^>]+>', '',raw))
        for rule in (r'复核修订|退回修订|只改本文件',r'内容只改\s*md|python3\s+build\.py',
                     r'build\.py[^\n]{0,60}568\s*[–—-]\s*573'):
            hit=re.search(rule,body)
            if hit:
                errors.append(f'{name} 含内部操作说明或过期定位 {hit.group()}')
    return errors


def check(c,root,folder,config,names,invoke):
    sub=config["projectScope"]["directory"]
    if config["mode"] in ("report-html","report-pdf"):
        site=root/sub
        report=site/"synthesis.html"
        target=site/config["targets"][0]
        if set(names)!={str(target.relative_to(root))} or any(f.resolve()!=f or not f.is_file() for f in (report,target)):
            return dict(ok=False,error="报告输入缺失或目标越界")
        try:
            doc=delivery["Page"](report)
            delivery["verify_report"](doc,target if config["mode"]=="report-pdf" else None)
            return dict(ok=True,headings=doc.headings,mode=config["mode"])
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            return dict(ok=False,error=str(e))
    if config["mode"]=="documents":
        missing=set(config["targets"])-{Path(n).name for n in names}
        errors=[]
        if (not missing and sub=="广东电网营销域梳理" and
                {"00_资料包索引.md","22_待补清单.md"}<=set(config["targets"])):
            errors=runpy.run_path(str(Path(__file__).with_name("index_checks.py")))["check"](root/sub,c["BASE"])
        return dict(ok=not missing and not errors,missing=sorted(missing),documents=sorted(names),errors=errors)
    with tempfile.TemporaryDirectory() as tmp:
        dest=Path(tmp).resolve()
        for name in files(c,root,config):
            src=root/name
            if src.resolve()!=src:
                raise ValueError("验证输入重定向")
            out=dest/name
            out.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(src,out)
        site=dest/sub
        if config["mode"]=="tests":
            outcome=invoke([sys.executable,"-B","-E","-s","-m","unittest","discover","-s","tests"],site,folder,"knowledge-tests")
            if not outcome["ok"]:
                tail=outcome.get("tail","")
                if "FileNotFoundError" in tail:
                    outcome["diagnosis"]="隔离副本缺文件，核对交付类型及敏感文件名过滤，使用允许的测试数据在临时目录重建依赖"
                elif re.search(r"(/tmp[^/]+/site)\1",tail):
                    outcome["diagnosis"]="临时目录位于站点内，按输入清单复制，避免递归复制输出"
            return outcome
        if config["mode"]=="site" and not (site/"build.py").is_file():
            raise ValueError("未找到可信知识站构建入口")
        def pages():
            return {f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in site.glob("*.html")
                    if f.is_file() and f.resolve()==f and f.stat().st_size}
        source_only=config["mode"]=="build-source"
        def inputs():
            return {p.relative_to(site):hashlib.sha256(p.read_bytes()).digest()
                    for p in site.rglob("*") if p.is_file() and (p.parent!=site or p.suffix!=".html")}
        if source_only:
            originals=inputs()
        before=pages()
        for i in (1,2):
            outcome=invoke([sys.executable,"-B","-E","-s","build.py"],site,folder,"build"+str(i))
            if not outcome["ok"]:
                return outcome
            if source_only and (any(p.is_symlink() for p in site.rglob("*")) or inputs()!=originals):
                return dict(ok=False,error="隔离构建改写非页面输入或生成范围外文件",build=i)
            if i==1:
                first=pages()
        second=pages()
        unstable=sorted(k for k in set(first)|set(second) if first.get(k)!=second.get(k))
        removed=sorted(set(before)-set(second))
        unpublished=sorted(k for k in first if before.get(k)!=first[k])
        drift=sorted(set(unstable+removed+([] if source_only else unpublished)))
        if config["mode"]=="build" and sub=="广东电网营销域梳理":
            errors=publication_errors(site,second)
            if {"index.html","knowledge.html","assets.html","materials-index.html","operations.html","stakeholders.html","opportunities.html"}<=second.keys():
                errors.extend(delivery["site_findings"](site))
            if errors:
                return dict(ok=False,errors=errors,drift=drift[:15])
        return dict(ok=bool(second) and not drift,pages=len(second),builds=2,drift=drift[:15],
                    renderedHash=hashlib.sha256(json.dumps(second,sort_keys=True).encode()).hexdigest(),
                    unstable=unstable[:15],removed=removed[:15],pendingPublication=len(unpublished),
                    phase=config["mode"])
