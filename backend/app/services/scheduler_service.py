"""Scheduler service — periodic AI Agent patrol via APScheduler."""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

logger = logging.getLogger("scheduler")


class SchedulerService:
    """Manages scheduled patrol jobs with three tiers: daily / weekly / monthly."""

    def __init__(self) -> None:
        self._scheduler: Any = None
        self._jobs: dict[str, dict] = {}
        self._history: list[dict] = []

    def start(self, org_id: str = "default") -> None:
        """Start the APScheduler background scheduler with default jobs."""
        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            from apscheduler.triggers.cron import CronTrigger
        except ImportError:
            logger.warning("APScheduler not installed — scheduled patrols disabled. pip install apscheduler")
            self._register_fallback_jobs(org_id)
            return

        self._scheduler = BackgroundScheduler(timezone="Asia/Shanghai")

        self._scheduler.add_job(
            self._run_patrol,
            CronTrigger(hour=6, minute=0),
            id="daily_patrol",
            kwargs={"org_id": org_id, "level": "daily"},
            replace_existing=True,
        )
        self._jobs["daily_patrol"] = {
            "id": "daily_patrol",
            "level": "daily",
            "label": "日巡 — 关键指标越限检查",
            "cron": "0 6 * * *",
            "enabled": True,
        }

        self._scheduler.add_job(
            self._run_patrol,
            CronTrigger(day_of_week="mon", hour=2, minute=0),
            id="weekly_patrol",
            kwargs={"org_id": org_id, "level": "weekly"},
            replace_existing=True,
        )
        self._jobs["weekly_patrol"] = {
            "id": "weekly_patrol",
            "level": "weekly",
            "label": "Maintainer巡 — 全量扫描 + 趋势分析",
            "cron": "0 2 * * MON",
            "enabled": True,
        }

        self._scheduler.add_job(
            self._run_patrol,
            CronTrigger(day=1, hour=1, minute=0),
            id="monthly_patrol",
            kwargs={"org_id": org_id, "level": "monthly"},
            replace_existing=True,
        )
        self._jobs["monthly_patrol"] = {
            "id": "monthly_patrol",
            "level": "monthly",
            "label": "月巡 — 深度扫描 + RAG 根因 + 关联分析",
            "cron": "0 1 1 * *",
            "enabled": True,
        }

        self._scheduler.start()
        logger.info("SchedulerService started with %d jobs", len(self._jobs))

    def _register_fallback_jobs(self, org_id: str) -> None:
        """Register job metadata even when APScheduler is not installed."""
        for jid, label, cron, level in [
            ("daily_patrol", "日巡 — 关键指标越限检查", "0 6 * * *", "daily"),
            ("weekly_patrol", "Maintainer巡 — 全量扫描 + 趋势分析", "0 2 * * MON", "weekly"),
            ("monthly_patrol", "月巡 — 深度扫描 + RAG 根因 + 关联分析", "0 1 1 * *", "monthly"),
        ]:
            self._jobs[jid] = {
                "id": jid, "level": level, "label": label,
                "cron": cron, "enabled": False,
            }

    def _run_patrol(self, org_id: str, level: str = "daily") -> None:
        """Execute a patrol run at the given level."""
        try:
            from backend.app.services.agent_service import agent_service
            result = agent_service.run_patrol(org_id)
            self._history.append({
                "level": level,
                "triggered_at": datetime.now(UTC).isoformat(),
                "summary": result.get("summary", {}),
                "patrol_id": result.get("patrol_id"),
            })
            if len(self._history) > 100:
                self._history = self._history[-100:]
            logger.info("[%s] patrol completed: %s", level, result.get("patrol_id"))
        except Exception as e:
            logger.error("[%s] patrol failed: %s", level, e)
            self._history.append({
                "level": level,
                "triggered_at": datetime.now(UTC).isoformat(),
                "error": str(e),
            })

    def trigger_now(self, org_id: str, level: str = "daily") -> dict:
        """Manually trigger a patrol immediately."""
        self._run_patrol(org_id, level)
        if self._history:
            return self._history[-1]
        return {"status": "triggered"}

    def get_status(self) -> dict:
        """Return current scheduler status including jobs and next run times."""
        jobs_info = []
        for jid, meta in self._jobs.items():
            info = {**meta}
            if self._scheduler:
                job = self._scheduler.get_job(jid)
                if job and job.next_run_time:
                    info["next_run"] = job.next_run_time.isoformat()
                else:
                    info["next_run"] = None
            else:
                info["next_run"] = None
            jobs_info.append(info)

        return {
            "scheduler_running": self._scheduler is not None and self._scheduler.running if self._scheduler else False,
            "jobs": jobs_info,
            "recent_history": self._history[-10:],
        }

    def shutdown(self) -> None:
        if self._scheduler:
            self._scheduler.shutdown(wait=False)


scheduler_service = SchedulerService()
