# Shelby Agent Console

macOS 上的 DeepSeek Harness 桌面插件。用于拆分需求、安排 Agent 任务、审查交付、管理版本和发布成果。

## 构建 1.0.0

开发环境需要 Python 3.10+、Node.js 20+、npm 和 Git。使用 macOS 生成和验证安装包。

```sh
npm ci --prefix runner --ignore-scripts
python3 packaging/build.py
python3 packaging/smoke.py
```

安装包和校验文件生成在 dist/。解压后先阅读「00 使用指南.html」。安装需要已初始化的 DeepSeek Harness，当前验证版本为 0.3.0-rc.4。安装包未签名。冒烟测试使用临时用户目录与模拟插件配置，调用本机 DSH 运行时，不向模型发送任务。

## 开发与测试

- agentctl、planning.py 和 dashboard.py 提供命令行、计划和看板接口。
- desktop/ 和 board/ 包含桌面插件与界面源码。运行 `node desktop/build.mjs` 生成 client.js。
- runner/ 处理任务、资源、交付验收与客户端调用。
- packaging/ 管理安装、升级、卸载和分发。

```sh
python3 -m unittest discover -s tests
NODE_PATH="$PWD/runner/node_modules" node tests/site_publication.cjs
```

测试封面生成需要 Pillow 与 macOS 宋体。浏览器测试需要 Chrome。

## 数据与权限

使用自己的模型账号和可信工作区。默认工作区为 ~/Shelby Workspace，项目记录在 .agentctl/。模型调用可能产生费用。网站和公众号需要另行配置，切勿提交凭据、工作区、真实文章或发布记录。GitHub Pages 发布使用单快照分支，仅限专用网站仓库，不要将本源码仓库用作发布目标。
