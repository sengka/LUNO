import asyncio
import logging

from app import main as main_module
from app.scheduler import create_scheduler, scheduler_heartbeat


def test_create_scheduler_registers_single_heartbeat_job():
    scheduler = create_scheduler(interval_seconds=60)

    jobs = scheduler.get_jobs()

    assert len(jobs) == 1
    assert jobs[0].id == "scheduler_heartbeat"
    assert jobs[0].trigger.interval.total_seconds() == 60


def test_scheduler_heartbeat_logs_probe(caplog):
    with caplog.at_level(logging.INFO, logger="app.scheduler"):
        asyncio.run(scheduler_heartbeat())

    assert "Zamanlanmış iş altyapısı çalışıyor." in caplog.text


def test_application_lifespan_starts_and_stops_scheduler(monkeypatch):
    class SchedulerStub:
        def __init__(self):
            self.started = False
            self.stopped = False

        def start(self):
            self.started = True

        def shutdown(self, wait=True):
            self.stopped = True

    scheduler = SchedulerStub()
    monkeypatch.setattr(main_module.settings, "SCHEDULER_ENABLED", True)
    monkeypatch.setattr(main_module, "create_scheduler", lambda interval: scheduler)

    async def run_lifespan():
        async with main_module.lifespan(main_module.app):
            assert main_module.app.state.scheduler is scheduler
            assert scheduler.started is True
            assert scheduler.stopped is False
        assert scheduler.stopped is True

    asyncio.run(run_lifespan())
