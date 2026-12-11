# -*- coding: utf-8 -*-
"""多账号任务调度：每账号独立启停、上下文隔离、进度落盘。"""
import random
import threading
import time
import traceback

from accounts_store import AccountsStore
from progress_store import ProgressStore
from config_merge import merge_effective_config

from api.answer import Tiku
from api.base import Account, Chaoxing
from api.logger import logger
from api.task_context import is_cancelled, start_thread_with_context
from api.task_logs import open_task_log, read_task_log
import main as main_module


class TaskAlreadyRunning(Exception):
    pass


def build_ocr_config(ocr: dict | None) -> dict | None:
    """把 Web 端的 OCR 配置换算成任务上下文配置；未启用返回 None。"""
    from api.vision_ocr import DEFAULT_OCR_PROMPT, PROVIDER_DEFAULTS

    ocr = ocr or {}
    provider = str(ocr.get("provider", "")).strip().lower()
    api_key = str(ocr.get("key", "")).strip()
    if not provider or not api_key:
        return None

    defaults = PROVIDER_DEFAULTS.get(provider, PROVIDER_DEFAULTS["openai_compatible"])
    endpoint = str(ocr.get("endpoint", "")).strip() or defaults["endpoint"]
    if not endpoint:
        return None
    model = str(ocr.get("model", "")).strip() or defaults["model"]

    return {
        "provider": provider,
        "endpoint": endpoint,
        "api_key": api_key,
        "model": model,
        "prompt": DEFAULT_OCR_PROMPT,
    }


class TaskManager:
    def __init__(self, accounts: AccountsStore, progress: ProgressStore, config_provider):
        self.accounts = accounts
        self.progress = progress
        self.config_provider = config_provider  # 无参可调用，返回全局配置
        self._runtime: dict[str, dict] = {}
        self._lock = threading.Lock()
        self.start_stagger_range = (3.0, 5.0)

    # ---------- 状态查询 ----------

    def is_running(self, username: str) -> bool:
        runtime = self._runtime.get(username)
        if runtime is None:
            return False
        thread = runtime.get("thread")
        return bool(thread and thread.is_alive() and runtime["status"].get("status") == "running")

    def get_status(self, username: str) -> dict | None:
        runtime = self._runtime.get(username)
        if runtime is None:
            return self.progress.get(username)

        thread = runtime.get("thread")
        if thread is None:
            # start() 持锁期间先写 runtime、落盘后才赋线程，轮询可能读到这个中间态；
            # thread 尚未赋值是「启动中」而非「已退出」，误对账会让防顶号守卫失效
            return dict(runtime["status"])

        if thread.is_alive():
            status = dict(runtime["status"])
            if status.get("status") == "running" and runtime["cancel_event"].is_set():
                status["status"] = "stopping"  # 停止指令已发出，线程仍在收尾
            return status

        # 先判存活再读状态：线程已退出就不会再有人写 runtime["status"]，重读即无竞态
        status = dict(runtime["status"])
        if status.get("status") != "running":
            return status

        # 线程退出却没走到收尾：对账为意外中断，否则前端会永远认为任务在运行，
        # 既禁用「刷新课程」，又让 stop() 因 is_running 为假变成空操作
        finished_at = time.time()
        runtime["status"]["status"] = "interrupted"
        runtime["status"]["finished_at"] = finished_at
        logger.warning(f"账号 {username} 任务线程已退出但状态仍为运行中，已对账为意外中断")
        snapshot = self.progress.get(username) or {}
        snapshot["status"] = "interrupted"
        if not snapshot.get("finished_at"):
            snapshot["finished_at"] = finished_at
        self.progress.update(username, snapshot, force=True)
        return dict(runtime["status"])

    def get_details(self, username: str) -> dict | None:
        runtime = self._runtime.get(username)
        return dict(runtime["details"]) if runtime else None

    def get_logs(self, username: str, after: int = 0) -> list[dict]:
        return read_task_log(username, after=after)

    def list_statuses(self) -> list[dict]:
        result = []
        for account in self.accounts.list():
            username = account["username"]
            result.append({
                "username": username,
                "note": account.get("note", ""),
                "status": self.get_status(username) or {"status": "idle"},
            })
        return result

    # ---------- 登录验证 / 选课 ----------

    def validate_account(self, username: str, password: str) -> dict:
        chaoxing = Chaoxing(account=Account(username, password), tiku=Tiku(), persist_cookies=False)
        return chaoxing.login(login_with_cookies=False)

    def fetch_courses(self, username: str, password: str) -> dict:
        chaoxing = Chaoxing(account=Account(username, password), tiku=Tiku(), persist_cookies=False)
        login_result = chaoxing.login(login_with_cookies=False)
        if not login_result.get("status"):
            return login_result
        return {"status": True, "data": chaoxing.get_course_list()}

    # ---------- 启停 ----------

    def start(self, username: str) -> None:
        account = self.accounts.get(username)
        if account is None:
            raise KeyError(username)

        # 检查与创建必须原子：锁外的 is_running 检查会被并发启动同时通过
        with self._lock:
            if self.is_running(username):
                raise TaskAlreadyRunning(username)

            effective = merge_effective_config(self.config_provider(), account.get("override"))
            common_config = {
                "username": account["username"],
                "password": account["password"],
                "course_list": account.get("selected_courses") or None,
                "speed": effective["speed"],
                "jobs": effective["jobs"],
                "notopen_action": effective["notopen_action"],
                "use_cookies": False,
            }
            chaoxing = main_module.init_chaoxing(
                common_config,
                effective["tiku_config"],
                ai_config=effective["ai_config"],
                persist_cookies=False,
            )
            cancel_event = threading.Event()

            now = time.time()
            open_task_log(username)
            self._runtime[username] = {
                "thread": None,
                "cancel_event": cancel_event,
                "chaoxing": chaoxing,
                "status": {
                    "status": "running",
                    "progress": 0,
                    "total": 0,
                    "current_course": "",
                    "current_chapter": "",
                    "current_task": "",
                    "start_time": now,
                    "stats": {
                        "total_chapters": 0,
                        "completed_chapters": 0,
                        "total_tasks": 0,
                        "completed_tasks": 0,
                        "failed_tasks": 0,
                        "skipped_tasks": 0,
                    },
                },
                "details": {"courses": [], "active_jobs": {}},
            }
            self.progress.update(username, {
                "status": "running",
                "percent": 0,
                "stats": self._runtime[username]["status"]["stats"],
                "started_at": now,
                "finished_at": None,
            }, force=True)

            context = {
                "task_id": username,
                "session": chaoxing.session,
                "ocr_config": build_ocr_config(effective["ocr_config"]),
                "cancel_event": cancel_event,
            }
            thread = start_thread_with_context(
                self._run_task,
                args=(username, common_config, effective),
                context=context,
                daemon=True,
            )
            self._runtime[username]["thread"] = thread

    def stop(self, username: str) -> bool:
        runtime = self._runtime.get(username)
        if runtime is None or not self.is_running(username):
            return False
        runtime["cancel_event"].set()
        logger.info(f"已向账号 {username} 发送停止指令")
        return True

    def stop_all(self) -> None:
        for account in self.accounts.list():
            self.stop(account["username"])

    def start_all(self) -> None:
        """协调线程里逐个启动全部账号，登录错峰避免风控。"""
        def coordinator():
            for account in self.accounts.list():
                username = account["username"]
                try:
                    self.start(username)
                except TaskAlreadyRunning:
                    continue
                except Exception as exc:
                    logger.warning(f"启动账号 {username} 失败: {exc}")
                low, high = self.start_stagger_range
                time.sleep(random.uniform(low, high))

        threading.Thread(target=coordinator, daemon=True).start()

    # ---------- 任务主体 ----------

    def _run_task(self, username: str, common_config: dict, effective: dict):
        from api.notification import Notification

        runtime = self._runtime[username]
        chaoxing = runtime["chaoxing"]
        status = runtime["status"]
        details = runtime["details"]
        notification = None

        def flush_progress(force: bool = False):
            stats = status["stats"]
            total = stats.get("total_tasks") or 0
            percent = round(stats.get("completed_tasks", 0) / total * 100, 1) if total else 0.0
            courses = []
            for course_detail in details["courses"]:
                chapters = course_detail.get("chapters", [])
                courses.append({
                    "title": course_detail.get("title", ""),
                    "status": course_detail.get("status", "pending"),
                    "completed_tasks": sum(
                        ch.get("jobCount", 1) for ch in chapters if ch.get("has_finished")
                    ),
                    "total_tasks": sum(ch.get("jobCount", 1) for ch in chapters),
                })
            self.progress.update(username, {
                "status": status["status"],
                "percent": percent,
                "stats": dict(stats),
                "started_at": status.get("start_time"),
                "finished_at": status.get("finished_at"),
                "course": status.get("current_course", ""),
                "chapter": status.get("current_chapter", ""),
                "courses": courses,
            }, force=force)

        def update_video_progress(course, job, current_time, duration):
            try:
                details["active_jobs"][job["jobid"]] = {
                    "course_name": course["title"],
                    "job_name": job.get("name", "未知任务"),
                    "current_time": current_time,
                    "duration": duration,
                    "progress": (current_time / duration * 100) if duration > 0 else 0,
                    "timestamp": time.time(),
                }
                current_ts = time.time()
                expired = [jid for jid, info in details["active_jobs"].items() if current_ts - info["timestamp"] > 10]
                for jid in expired:
                    details["active_jobs"].pop(jid, None)
            except Exception:
                pass

        def chapter_start_callback(course_obj, point_obj):
            try:
                status["current_course"] = course_obj.get("title", status.get("current_course", ""))
                status["current_chapter"] = point_obj.get("title", "")
            except Exception as exc:
                logger.debug(f"更新当前章节状态失败: {exc}")

        def chapter_done_callback(course_obj, point_obj):
            try:
                stats = status["stats"]
                course_id = course_obj.get("courseId")
                target_course = next((c for c in details["courses"] if c.get("id") == course_id), None)
                if not target_course:
                    return
                for chapter in target_course.get("chapters", []):
                    if chapter.get("id") == point_obj.get("id"):
                        if not chapter.get("has_finished"):
                            chapter["has_finished"] = True
                            chapter["status"] = "completed"
                            try:
                                job_count = int(chapter.get("jobCount", 1) or 1)
                            except (TypeError, ValueError):
                                job_count = 1
                            stats["completed_chapters"] += 1
                            stats["completed_tasks"] += job_count
                        else:
                            chapter["status"] = "completed"
                        break
                flush_progress(force=True)  # 章节完成必写，防止重启丢进度
            except Exception as exc:
                logger.debug(f"更新章节统计失败: {exc}")

        def task_skipped_callback(course_obj, point_obj, job_obj):
            try:
                stats = status["stats"]
                stats["skipped_tasks"] += 1
                course_id = course_obj.get("courseId")
                target_course = next((c for c in details["courses"] if c.get("id") == course_id), None)
                if not target_course:
                    return
                for chapter in target_course.get("chapters", []):
                    if chapter.get("id") == point_obj.get("id"):
                        chapter["status"] = "skipped"
                        chapter["skipped_tasks"] = chapter.get("skipped_tasks", 0) + 1
                        break
                flush_progress(force=True)
            except Exception as exc:
                logger.debug(f"更新跳过任务统计失败: {exc}")

        try:
            common_config["video_progress_callback"] = update_video_progress
            common_config["chapter_start_callback"] = chapter_start_callback
            common_config["chapter_done_callback"] = chapter_done_callback
            common_config["task_skipped_callback"] = task_skipped_callback

            login_result = chaoxing.login(login_with_cookies=False)
            if not login_result["status"]:
                status["status"] = "error"
                status["error"] = login_result.get("msg") or "登录失败"
                logger.error(f"账号 {username} 登录失败: {status['error']}")
                return

            notification = Notification()
            notification.config_set(effective["notification_config"])
            notification = notification.get_notification_from_config()
            notification.init_notification()

            all_courses = chaoxing.get_course_list()
            course_task = main_module.filter_courses(all_courses, common_config.get("course_list"))
            status["total"] = len(course_task)

            for course in course_task:
                details["courses"].append({
                    "id": course["courseId"],
                    "title": course["title"],
                    "status": "pending",
                    "chapters": [],
                    "start_time": None,
                    "end_time": None,
                })

            flush_progress(force=True)  # 课程清单已定，先落盘让排队课程尽早可查

            for idx, course in enumerate(course_task):
                if is_cancelled():
                    logger.info("任务已取消, 停止后续课程")
                    break

                course_detail = details["courses"][idx]
                course_detail["status"] = "running"
                course_detail["start_time"] = time.time()
                status["current_course"] = course["title"]
                status["progress"] = idx

                try:
                    point_list = chaoxing.get_course_point(course["courseId"], course["clazzId"], course["cpi"])
                    points = point_list.get("points", [])
                    stats = status["stats"]
                    stats["total_chapters"] += len(points)

                    for point in points:
                        has_finished = point.get("has_finished", False)
                        try:
                            job_count = int(point.get("jobCount", 1) or 1)
                        except (TypeError, ValueError):
                            job_count = 1
                        course_detail["chapters"].append({
                            "id": point.get("id"),
                            "title": point.get("title", ""),
                            "status": "completed" if has_finished else "pending",
                            "has_finished": has_finished,
                            "jobCount": job_count,
                        })
                        stats["total_tasks"] += job_count
                        if has_finished:
                            stats["completed_chapters"] += 1
                            stats["completed_tasks"] += job_count

                    main_module.process_course(chaoxing, course, common_config)

                    course_has_skips = False
                    for chapter in course_detail["chapters"]:
                        if chapter.get("has_finished"):
                            chapter["status"] = "completed"
                        if chapter.get("status") == "skipped" or chapter.get("skipped_tasks", 0):
                            course_has_skips = True
                    course_detail["status"] = "partial" if course_has_skips else "completed"
                    course_detail["end_time"] = time.time()
                except Exception as course_error:
                    logger.error(f"课程处理失败 {course['title']}: {course_error}")
                    course_detail["status"] = "error"
                    course_detail["error"] = str(course_error)
                    course_detail["end_time"] = time.time()

                status["progress"] = idx + 1
                flush_progress()

            status["status"] = "cancelled" if is_cancelled() else "completed"
            if status["status"] == "completed" and notification:
                notification.send("超星学习通: 所有课程学习任务已完成")

        except Exception as exc:
            logger.error(f"任务执行错误: {exc}")
            status["status"] = "error"
            status["error"] = str(exc)
            if notification:
                try:
                    notification.send(f"超星学习通: 出现错误 {type(exc).__name__}: {exc}\n{traceback.format_exc()}")
                except Exception:
                    pass
        finally:
            status["finished_at"] = time.time()
            flush_progress(force=True)
