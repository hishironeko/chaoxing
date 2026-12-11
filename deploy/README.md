# 部署脚本

一键部署 chaoxing-fanya：准备 Python 虚拟环境与依赖、按需构建前端、启动 Flask 服务。

| 平台 | 部署脚本 | 终止脚本 |
|---|---|---|
| Windows | `deploy.bat` | `stop.bat` |
| Linux / macOS（含 Git Bash） | `deploy.sh` | `stop.sh` |

## 前置要求

- Python ≥ 3.13（AGENTS.md 约定；脚本会自动校验版本）
- Node.js + npm（仅当前端产物 `web/dist` 缺失或使用 `--build` 时需要）

## 用法

```bash
# Windows（在项目根目录的 deploy/ 下）
deploy.bat                 # 部署并前台启动，Ctrl+C 停止
deploy.bat --build         # 强制重新构建前端后再启动
deploy.bat --skip-deps     # 跳过 pip 依赖安装，直接启动
set CHAOXING_PORT=8080 && deploy.bat   # 换端口（deploy.bat 不支持 --port 参数）

# Linux / macOS
chmod +x deploy.sh         # 首次使用赋予执行权限
./deploy.sh
./deploy.sh --build
./deploy.sh --skip-deps
./deploy.sh --port 8080    # 换端口，等价于 CHAOXING_PORT=8080 ./deploy.sh
```

## 脚本做什么

1. 定位 Python 3.13+（Windows 依次尝试 `py -3` / `python`；Unix 依次尝试 `python3.13` / `python3` / `python`）
2. 创建/复用 `.venv` 虚拟环境，安装 `requirements.txt`
3. 前端：`web/dist` 已存在则直接复用；缺失或 `--build` 时执行 `npm ci && npm run build`
4. 启动 `python app.py`（默认前台运行）

## 后台运行（可选）

```bash
# Linux / macOS
nohup .venv/bin/python app.py > server.log 2>&1 &

# Windows（PowerShell，独立进程，日志落盘）
Start-Process -FilePath ".venv\Scripts\python.exe" -ArgumentList "app.py" -WindowStyle Hidden `
  -RedirectStandardOutput "server.log" -RedirectStandardError "server.err.log"
```

## 终止服务

```bash
# Linux / macOS / Git Bash（默认找 5000 端口，也可传其他端口）
./stop.sh
./stop.sh 8080

# Windows（cmd）
stop.bat
stop.bat 8080
```

脚本按端口找到监听进程后，会校验其命令行包含 `app.py` 才终止，避免误杀恰好占用同一端口的其他程序；校验拿不到命令行时可加 `--force`（仅 `stop.sh`）强制终止。前台运行的服务直接在对应终端按 `Ctrl+C` 即可。

## macOS 首次部署

拿到 `chaoxing-fanya-macos.tar.gz` 这类源码包后：

```bash
tar -xzf chaoxing-fanya-macos.tar.gz
cd chaoxing-fanya

# 包经过网络传输/网盘时，Gatekeeper 会给脚本打上隔离属性，导致「无法验证开发者」
xattr -dr com.apple.quarantine . 2>/dev/null || true
chmod +x deploy/deploy.sh deploy/stop.sh

brew install python@3.13        # macOS 自带的 python3 版本通常不够
./deploy/deploy.sh
```

要点：

- **不需要装 Node.js**。包里已含构建好的 `web/dist`，`deploy.sh` 会直接复用；只有改前端源码时才需要 `npm` 并加 `--build`
- **必须在项目根目录启动**。`api/cxsecret_font.py` 的 `resource_path()` 按当前工作目录解析 `resource/font_map_table.json`，从别的目录跑会导致字体解密拿不到映射表。`deploy.sh` 内部已 `cd` 到根目录，手动启动时也别在别处执行 `python /path/to/app.py`
- **纯净包不含账号数据**。`data/accounts.json`、`cookies.txt`、`cache.json`、`web_config.json` 均未打包，首次启动会自动生成空配置与 `data/` 目录，账号需在网页上重新添加
- **5000 端口在 macOS 上通常是被 AirPlay 接收器占用**，不是残留进程。两条路：`./deploy/deploy.sh --port 8080` 换端口，或到「系统设置 → 通用 → 隔空投送与接力」关掉「隔空播放接收器」保留 5000。详见下面「更换端口」

## 更换端口

端口按 `CHAOXING_PORT` → `PORT` → `5000` 的顺序解析（见 `app.py` 的 `resolve_port()`）。

```bash
./deploy/deploy.sh --port 8080                                        # 推荐
CHAOXING_PORT=8080 python app.py                                      # 手动前台启动
CHAOXING_PORT=8080 nohup .venv/bin/python app.py > server.log 2>&1 &   # 手动后台启动
./deploy/stop.sh 8080                                                 # 停止时要带上同一个端口
```

- **换端口不需要重新构建前端**：`web/dist` 里的请求走相对路径 `/api`（`web/src/api/axios.js`），与端口无关
- 开发模式的代理目标读同一个环境变量（`web/vite.config.js`），`npm run dev` 无需改动
- 非法端口（非数字、超出 1-65535）会打印中文错误并退出，不会静默回落到 5000
- Windows 下 `deploy.bat` 没有 `--port` 参数，需先 `set CHAOXING_PORT=8080` 再执行

## 已知边界

- 服务监听 `0.0.0.0` 上的配置端口（默认 5000）且管理接口无鉴权，公网/不可信局域网部署请自行加反向代理与访问控制
- `data/`、`web_config.json`、`.venv/` 为本机数据，脚本不会触碰或清空它们
- 升级部署：拉取新代码后重跑脚本即可；`--build` 用于前端源码有改动时
