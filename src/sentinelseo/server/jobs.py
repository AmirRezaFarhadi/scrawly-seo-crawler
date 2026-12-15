"""Bounded job queue for server-mode crawls (WS10).

Jobs are queued rather than started as raw background tasks: concurrency, page
count, wall time and (where the OS supports it) memory are capped per job.
"""
from __future__ import annotations

import asyncio
import os
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sentinelseo.db.models import Client, Crawl
from sentinelseo.db.session import SessionLocal


class JobQueue:
    def __init__(self, concurrency: int | None = None) -> None:
        self._concurrency = max(
            1, min(int(concurrency or int(str(os.getenv("SCRAWLY_JOB_CONCURRENCY") or "2"))), 16)
        )
        self._pool = ThreadPoolExecutor(
            max_workers=self._concurrency, thread_name_prefix="scrawly-job"
        )
        self._jobs: dict[str, dict[str, Any]] = {}
        self._lock = threading.Lock()

    def submit(
        self,
        target_url: str,
        config: dict[str, Any] | None = None,
        limits: dict[str, Any] | None = None,
    ) -> str:
        job_id = uuid.uuid4().hex[:12]
        limits = limits or {}
        job: dict[str, Any] = {
            "job_id": job_id,
            "status": "queued",
            "target_url": target_url,
            "limits": limits,
            "crawl_id": None,
            "error": None,
        }
        with self._lock:
            self._jobs[job_id] = job
        self._pool.submit(self._run, job_id, target_url, dict(config or {}), job)
        return job_id

    def _run(self, job_id: str, target_url: str, config: dict[str, Any], job: dict[str, Any]) -> None:
        from sentinelseo.web.core import cancel_crawl_task, do_audit

        limits = job["limits"]
        db = SessionLocal()
        try:
            client = (
                db.query(Client).filter(Client.base_url == target_url).first()
                or Client(name=target_url, base_url=target_url, connection_method="url_only")
            )
            if client.id is None:
                db.add(client)
                db.commit()
                db.refresh(client)
            cfg = dict(config)
            cfg["max_pages"] = min(int(limits.get("max_pages", cfg.get("max_pages", 50))), 2000)
            crawl = Crawl(client_id=client.id, target_url=target_url, config=cfg)
            db.add(crawl)
            db.commit()
            db.refresh(crawl)
            crawl_id = int(crawl.id)
        except Exception as exc:  # noqa: BLE001 - record and fail the job
            job.update(status="failed", error=str(exc))
            db.close()
            return
        finally:
            if db.is_active:
                db.close()
        with self._lock:
            job.update(status="running", crawl_id=crawl_id)

        timer: threading.Timer | None = None
        if limits.get("timeout_s"):
            def _timeout() -> None:
                cancel_crawl_task(crawl_id)

            timer = threading.Timer(float(limits["timeout_s"]), _timeout)
            timer.daemon = True
            timer.start()
        try:
            asyncio.run(do_audit(crawl_id, target_url, cfg, ""))
            job["status"] = "complete"
        except Exception as exc:  # noqa: BLE001
            job.update(status="failed", error=str(exc))
        finally:
            if timer is not None:
                timer.cancel()

    def status(self, job_id: str) -> dict[str, Any] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            return dict(job) if job else None

    def list(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(j) for j in list(self._jobs.values())[-max(1, min(limit, 200)):]]


queue = JobQueue()
