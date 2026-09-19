# -*- coding: utf-8 -*-
"""多账号并行刷课 Web 服务：账号管理、独立启停、进度持久化、客户查询。"""
import os
import sys
import json
import time
from collections import deque
from typing import Dict

from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)
STATIC_DIR = os.path.join(SCRIPT_DIR, "web", "dist")

from accounts_store import AccountsStore
from progress_store import ProgressStore
from task_manager import TaskManager, TaskAlreadyRunning
from api.task_logs import latest_seq
from api.logger import logger

if os.path.exists(STATIC_DIR):
    app = Flask(__name__, static_folder=STATIC_DIR, static_url_path='')
else:
    app = Flask(__name__)

CORS(app)

CONFIG_FILE = os.path.join(SCRIPT_DIR, "web_config.json")
DATA_DIR = os.path.join(SCRIPT_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

# 删除账号时等待任务停止的最长时间（秒）
DELETE_STOP_TIMEOUT = 10.0
# 客户查询页限频：每 IP 每分钟最多次数
QUERY_RATE_LIMIT = 10
_QUERY_WINDOW = 60.0

manager = TaskManager(
    AccountsStore(os.path.join(DATA_DIR, "accounts.json")),
    ProgressStore(os.path.join(DATA_DIR, "progress.json")),
    config_provider=lambda: load_web_config(),
)
_query_hits: Dict[str, deque] = {}

_UPDATABLE_FIELDS = ("password", "note", "override", "selected_courses")


def load_web_config() -> Dict:
    """加载前端保存的全局配置"""
    if not os.path.exists(CONFIG_FILE):
        return {}
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            return loaded if isinstance(loaded, dict) else {}
    except Exception as e:
        logger.error(f"读取 Web 配置失败: {e}")
        return {}


def save_web_config(data: Dict) -> bool:
    """保存前端配置到本地 JSON 文件"""
    try:
        tmp_path = CONFIG_FILE + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, CONFIG_FILE)
        return True
    except Exception as e:
        logger.error(f"保存 Web 配置失败: {e}")
        return False


def _public_account(record: Dict) -> Dict:
    """账号记录对外展示时剔除密码"""
    return {key: value for key, value in record.items() if key != "password"}


# ==================== 账号管理 ====================

@app.route('/api/accounts', methods=['GET'])
def list_accounts():
    result = []
    for record in manager.accounts.list():
        entry = _public_account(record)
        entry["status"] = manager.get_status(record["username"]) or {"status": "idle"}
        result.append(entry)
    return jsonify({'status': True, 'data': result})


@app.route('/api/accounts', methods=['POST'])
def add_account():
    data = request.get_json(silent=True) or {}
    username = str(data.get('username') or '').strip()
    password = str(data.get('password') or '')
    if not username or not password:
        return jsonify({'status': False, 'msg': '账号或密码不能为空'}), 400
    if manager.accounts.get(username) is not None:
        return jsonify({'status': False, 'msg': '账号已存在'}), 409

    try:
        result = manager.validate_account(username, password)
    except Exception as e:
        logger.error(f"验证账号 {username} 出错: {e}")
        return jsonify({'status': False, 'msg': str(e)}), 500
    if not result.get('status'):
        return jsonify({'status': False, 'msg': result.get('msg') or '登录验证失败'}), 401

    record = manager.accounts.add(
        username,
        password,
        note=str(data.get('note') or ''),
        override=data.get('override'),
        selected_courses=data.get('selected_courses'),
    )
    return jsonify({'status': True, 'msg': '添加成功', 'data': _public_account(record)})


@app.route('/api/accounts/<username>', methods=['PUT'])
def update_account(username):
    if manager.accounts.get(username) is None:
        return jsonify({'status': False, 'msg': '账号不存在'}), 404

    data = request.get_json(silent=True) or {}
    fields = {key: value for key, value in data.items() if key in _UPDATABLE_FIELDS}
    if not fields:
        return jsonify({'status': False, 'msg': '没有可更新的字段'}), 400
    if 'password' in fields and manager.is_running(username):
        return jsonify({'status': False, 'msg': '账号正在运行，无法修改密码'}), 409

    record = manager.accounts.update(username, **fields)
    return jsonify({'status': True, 'msg': '更新成功', 'data': _public_account(record)})


@app.route('/api/accounts/<username>', methods=['DELETE'])
def delete_account(username):
    if manager.accounts.get(username) is None:
        return jsonify({'status': False, 'msg': '账号不存在'}), 404

    manager.stop(username)
    deadline = time.time() + DELETE_STOP_TIMEOUT
    while manager.is_running(username) and time.time() < deadline:
        time.sleep(0.05)
    if manager.is_running(username):
        return jsonify({'status': False, 'msg': '任务仍在运行，暂时无法删除'}), 409

    manager.accounts.remove(username)
    return jsonify({'status': True, 'msg': '删除成功'})


# ==================== 启停 ====================

@app.route('/api/accounts/<username>/start', methods=['POST'])
def start_account(username):
    try:
        manager.start(username)
    except KeyError:
        return jsonify({'status': False, 'msg': '账号不存在'}), 404
    except TaskAlreadyRunning:
        return jsonify({'status': False, 'msg': '该账号已有任务在运行'}), 409
    except Exception as e:
        logger.error(f"启动账号 {username} 失败: {e}")
        return jsonify({'status': False, 'msg': str(e)}), 500
    return jsonify({'status': True, 'msg': '已启动'})


@app.route('/api/accounts/<username>/stop', methods=['POST'])
def stop_account(username):
    if manager.accounts.get(username) is None:
        return jsonify({'status': False, 'msg': '账号不存在'}), 404
    stopped = manager.stop(username)
    return jsonify({'status': True, 'msg': '已发送停止指令' if stopped else '当前没有运行中的任务', 'stopped': stopped})


@app.route('/api/accounts/start-all', methods=['POST'])
def start_all():
    manager.start_all()
    return jsonify({'status': True, 'msg': '已开始逐个启动全部账号（登录错峰）'})


@app.route('/api/accounts/stop-all', methods=['POST'])
def stop_all():
    manager.stop_all()
    return jsonify({'status': True, 'msg': '已向全部账号发送停止指令'})


# ==================== 状态 / 详情 / 日志 ====================

@app.route('/api/accounts/<username>/status', methods=['GET'])
def account_status(username):
    if manager.accounts.get(username) is None:
        return jsonify({'status': False, 'msg': '账号不存在'}), 404
    return jsonify({'status': True, 'data': manager.get_status(username) or {"status": "idle"}})


@app.route('/api/accounts/<username>/details', methods=['GET'])
def account_details(username):
    if manager.accounts.get(username) is None:
        return jsonify({'status': False, 'msg': '账号不存在'}), 404
    return jsonify({'status': True, 'data': manager.get_details(username) or {"courses": [], "active_jobs": {}}})


@app.route('/api/accounts/<username>/logs', methods=['GET'])
def account_logs(username):
    if manager.accounts.get(username) is None:
        return jsonify({'status': False, 'msg': '账号不存在'}), 404
    try:
        after = int(request.args.get('after', 0) or 0)
    except ValueError:
        after = 0
    lines = manager.get_logs(username, after=after)
    return jsonify({'status': True, 'data': {'lines': lines, 'cursor': latest_seq(username)}})


@app.route('/api/accounts/<username>/courses', methods=['GET'])
def account_courses(username):
    account = manager.accounts.get(username)
    if account is None:
        return jsonify({'status': False, 'msg': '账号不存在'}), 404
    if manager.is_running(username):
        return jsonify({'status': False, 'msg': '账号正在运行，无法重新登录获取课程'}), 409
    try:
        result = manager.fetch_courses(username, account['password'])
    except Exception as e:
        logger.error(f"获取课程列表失败 {username}: {e}")
        return jsonify({'status': False, 'msg': str(e)}), 500
    if not result.get('status'):
        return jsonify({'status': False, 'msg': result.get('msg') or '获取课程列表失败'}), 401
    return jsonify(result)


# ==================== 客户进度查询 ====================

def _query_rate_ok(ip: str) -> bool:
    now = time.time()
    hits = _query_hits.setdefault(ip, deque())
    while hits and now - hits[0] > _QUERY_WINDOW:
        hits.popleft()
    if len(hits) >= QUERY_RATE_LIMIT:
        return False
    hits.append(now)
    return True


@app.route('/api/query/progress', methods=['GET'])
def query_progress():
    if not _query_rate_ok(request.remote_addr or 'unknown'):
        return jsonify({'status': False, 'msg': '查询过于频繁，请稍后再试'}), 429

    phone = (request.args.get('phone') or '').strip()
    snapshot = manager.progress.get(phone) if phone else None
    # 命中与未命中返回同构字段，防止账号枚举
    if snapshot:
        stats = snapshot.get('stats') or {}
        data = {
            'status': snapshot.get('status', 'unknown'),
            'percent': snapshot.get('percent', 0),
            'updated_at': snapshot.get('updated_at'),
            'completed': stats.get('completed_tasks', 0),
            'total': stats.get('total_tasks', 0),
            'courses': snapshot.get('courses', []),
        }
    else:
        data = {'status': 'unknown', 'percent': 0, 'updated_at': None,
                'completed': 0, 'total': 0, 'courses': []}
    return jsonify({'status': True, 'data': data})


# ==================== 全局配置 ====================

@app.route('/api/config', methods=['GET', 'POST'])
def web_config():
    if request.method == 'GET':
        return jsonify({'status': True, 'data': load_web_config()})

    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({'status': False, 'msg': '配置格式错误'}), 400
    if not save_web_config({**load_web_config(), **data}):
        return jsonify({'status': False, 'msg': '保存失败'}), 500
    return jsonify({'status': True, 'msg': '保存成功'})


@app.route('/api/health', methods=['GET'])
def health():
    """健康检查"""
    return jsonify({'status': True, 'msg': 'OK'})


# ==================== 静态文件服务（便携版支持） ====================

@app.route('/')
def serve_index():
    """服务前端首页"""
    if os.path.exists(STATIC_DIR):
        return send_from_directory(STATIC_DIR, 'index.html')
    return jsonify({'status': False, 'msg': '前端未构建，请访问 http://localhost:5173 使用开发模式'}), 404


@app.route('/<path:path>')
def serve_static(path):
    """服务静态文件，支持 SPA 客户端路由"""
    if os.path.exists(STATIC_DIR):
        if path.startswith('api/'):
            return jsonify({'status': False, 'msg': 'Not Found'}), 404

        file_path = os.path.join(STATIC_DIR, path)
        if os.path.exists(file_path) and os.path.isfile(file_path):
            return send_from_directory(STATIC_DIR, path)

        return send_from_directory(STATIC_DIR, 'index.html')

    return jsonify({'status': False, 'msg': '前端未构建'}), 404


DEFAULT_PORT = 5000


def resolve_port() -> int:
    """按 CHAOXING_PORT → PORT → 默认值解析监听端口。

    非法值直接抛错而不静默回落到 5000：端口配错时静默换端口会让人以为服务没起来。
    macOS 的 5000 常被 AirPlay 接收器占用，此时设 CHAOXING_PORT 换个端口即可。
    """
    for name in ("CHAOXING_PORT", "PORT"):
        raw = (os.environ.get(name) or "").strip()
        if not raw:
            continue
        try:
            port = int(raw)
        except ValueError:
            raise ValueError(f"{name}={raw!r} 不是合法端口号") from None
        if not 1 <= port <= 65535:
            raise ValueError(f"{name}={port} 超出端口范围 1-65535")
        return port
    return DEFAULT_PORT


if __name__ == "__main__":
    try:
        port = resolve_port()
    except ValueError as exc:
        logger.error(f"端口配置错误: {exc}")
        sys.exit(1)

    if os.path.exists(STATIC_DIR):
        logger.info(f"检测到前端构建，将提供静态文件服务: {STATIC_DIR}")
        logger.info(f"请在浏览器中打开: http://localhost:{port}")
    else:
        logger.info("未检测到前端构建，仅提供 API 服务")
        logger.info("前端开发模式请访问: http://localhost:3000")

    # use_reloader=False 避免热重载导致后台线程崩溃
    app.run(host='0.0.0.0', port=port, debug=True, use_reloader=False)
