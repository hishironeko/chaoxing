import time

from api.config import GlobalConst as gc
from api.live import Live
from api.logger import logger
from api.task_context import is_cancelled
import threading


def _interruptible_sleep(seconds: float) -> bool:
    """按 1s 分片睡眠；被取消时提前返回 False"""
    deadline = time.time() + seconds
    while time.time() < deadline:
        if is_cancelled():
            return False
        time.sleep(min(1.0, deadline - time.time()))
    return not is_cancelled()


class LiveProcessor:
    @staticmethod
    def run_live(live: Live, speed: float = 1.0):
        """循环提交直播时长，直到达到总时长；任务被取消时立即返回 False"""
        # 获取直播状态（包含总时长）
        live_status = live.get_status()
        if not live_status:
            logger.error("直播状态获取失败，无法继续")
            return False

        # 解析直播总时长（单位：秒）
        try:
            duration = live_status.get("temp", {}).get("data", {}).get("duration", 0)
            if not duration:
                logger.warning("无法获取直播总时长，默认按30分钟处理")
                duration = 30 * 60  # 默认30分钟
        except Exception as e:
            logger.error(f"解析直播时长失败: {str(e)}")
            return False

        # 根据播放速度调整所需时间
        adjusted_duration = duration / speed
        total_minutes = (int(adjusted_duration) + 59) // 60  # 转换为分钟（向上取整）
        logger.info(f"开始刷取直播'{live.name}'，总时长{total_minutes}分钟（已根据倍速调整）")

        # 循环提交时长（每59秒一次，模拟持续观看）
        for i in range(total_minutes):
            if is_cancelled():
                logger.info(f"直播'{live.name}'任务已取消，停止观看")
                return False

            logger.info(f"直播'{live.name}'已观看{i+1}/{total_minutes}分钟")
            success = live.do_finish()  # 提交当前时长
            if not success:
                logger.warning(f"第{i+1}分钟时长提交失败，将重试")
                # 失败重试一次
                if not _interruptible_sleep(5):
                    return False
                live.do_finish()

            # 根据倍速调整间隔时间
            if not _interruptible_sleep(59 / speed):
                return False

        logger.success(f"直播'{live.name}'时长刷取完成")
        return True
