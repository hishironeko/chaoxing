# AGENTS.md

超星学习通/尔雅/泛雅的全自动无人值守刷课工具。Python 后端（Flask API + 命令行）+ React 前端。与用户交流使用中文。

## 结构

- `main.py` — 命令行运行入口（`python main.py -h` 看参数）
- `app.py` — Flask Web 服务，端口 5000，直接托管 `web/dist` 静态产物
- `api/` — 核心逻辑：登录、课程、任务点、题库（`Tiku`）、直播等超星接口封装
- `web/` — React 18 + Vite 5 + Tailwind 前端，开发命令见 `web/package.json`
- `config.ini.example` — 账号配置模板，运行前复制为 `config.ini`
- `.agents/skills/` — 共享技能（Matt Pocock 工作流），所有 agent 从这里读取；`.qoder/skills/` 是 Qoder 的副本

## 运行

- Python ≥ 3.13，依赖 `pip install -r requirements.txt`（仓库也带 `uv.lock`）
- Web 服务：`python app.py`；前端开发：`cd web && npm run dev`（3000 端口，`/api` 代理到 5000）
- 前端改动后必须 `cd web && npm run build` 重新产出 `web/dist`，否则 `app.py` 托管的仍是旧产物

## 开发流程

技能位于 `.agents/skills/`，每个技能的 `SKILL.md` 是用法说明。按阶段取用：

1. 非平凡需求动手前，先用 `grilling` 把方案拷问到没有模糊分支
2. 涉及模块接口时用 `codebase-design` 定方案，`tdd` 测试先行实现
3. 报障/变慢走 `diagnosing-bugs`，合并冲突走 `resolving-merge-conflicts`
4. 收尾前过一遍 `code-review`：既符合本仓库规范，也符合最初需求，两条都成立才算完成
5. 重构与架构机会用 `improve-codebase-architecture` 评估

技能的更新与增删用 `npx skills@1.5.22`（`update -p` / `add` / `remove`），装完同步 `.qoder/skills/` 副本。技能是第三方内容且以 agent 权限运行，先读 `SKILL.md` 再使用。

## 约定

- 提交信息用英文 Conventional Commits（如 `docs: refresh README`）
- 日志与提示面向中文用户，保持中文
- 不要把真实账号密码写进仓库；`config.ini` 仅供本地使用

## Agent skills

### Issue tracker

Issue 以本地 markdown 文件形式存放在 `.scratch/<feature>/`，不使用远程追踪器。See `docs/agents/issue-tracker.md`.

### Triage labels

使用五个默认 triage 标签（needs-triage / needs-info / ready-for-agent / ready-for-human / wontfix）。See `docs/agents/triage-labels.md`.

### Domain docs

单上下文布局：root `CONTEXT.md` + `docs/adr/`。See `docs/agents/domain.md`.
