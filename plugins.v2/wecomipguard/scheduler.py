"""A single serialized worker for periodic work, UI commands, QR polling and retries."""

import time
from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Condition, Event, Thread, current_thread


@dataclass
class Job:
    due: float
    callback: Callable = field(repr=False)
    interval: float = 0


class Scheduler:
    def __init__(self, on_error, clock=time.monotonic, wall=time.time):
        self.clock = clock
        self.wall = wall
        self.on_error = on_error
        self.cv = Condition()
        self.stopping = Event()
        self.thread = None
        self.jobs = {}
        self.running = ""

    def schedule(self, name, callback, delay=0, interval=0, replace=False):
        with self.cv:
            if self.stopping.is_set():
                return False
            if not replace and (name == self.running or name in self.jobs):
                return False
            self.jobs[name] = Job(self.clock() + delay, callback, interval)
            self.cv.notify()
            return True

    def cancel(self, name):
        with self.cv:
            self.jobs.pop(name, None)
            self.cv.notify()

    def queued(self, *names):
        with self.cv:
            return any(name in self.jobs for name in names)

    def start(self):
        with self.cv:
            if self.thread or self.stopping.is_set():
                return
            self.thread = Thread(target=self._run, daemon=True, name="WeComIPGuard")
            self.thread.start()

    def _next(self):
        return min(self.jobs, key=lambda k: self.jobs[k].due, default=None)

    def status(self):
        with self.cv:
            name = self._next()
            next_at = self.wall() + max(0, self.jobs[name].due - self.clock()) if name else 0
            return {
                "running": self.running,
                "next_at": int(next_at),
                "next_task": name or "",
                "jobs": len(self.jobs),
            }

    def run_due(self):
        """Run one due job. Periodic slots missed while busy are coalesced."""
        with self.cv:
            name = self._next()
            if not name or self.running or self.stopping.is_set() or self.jobs[name].due > self.clock():
                return False
            job = self.jobs.pop(name)
            self.running = name
        try:
            job.callback()
        except Exception as exc:
            try:
                self.on_error(name, exc)
            except Exception:
                # An unavailable state directory or notification channel must not kill the worker.
                pass
        finally:
            with self.cv:
                if job.interval and name not in self.jobs and not self.stopping.is_set():
                    job.due += max(1, int((self.clock() - job.due) / job.interval) + 1) * job.interval
                    self.jobs[name] = job
                self.running = ""
                self.cv.notify_all()
        return True

    def _run(self):
        while True:
            with self.cv:
                # The stop signal and the transition to wait must share this lock.
                if self.stopping.is_set():
                    return
                name = self._next()
                delay = self.jobs[name].due - self.clock() if name else None
                if delay is None or delay > 0:
                    self.cv.wait(delay)
                    continue
            self.run_due()

    def stop(self):
        with self.cv:
            self.stopping.set()
            self.jobs.clear()
            self.cv.notify_all()
        if self.thread and self.thread is not current_thread():
            self.thread.join()
