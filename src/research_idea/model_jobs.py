"""Overlap provider calls while keeping research state on the project owner thread.

A job yields one callable at a time and receives its completed Future. Only
the callable (model I/O or a retry delay) goes to a thread. All SQLite access,
budget reservations, evidence checks, feedback routing and callbacks stay
on the caller. A job can use earlier results without waiting for other jobs.
"""
from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from contextlib import contextmanager
from contextvars import ContextVar
from copy import copy
from threading import Event, Lock

# Scoped to one pool, including the CLI used by the direct HTTP adapter.
_cancel = ContextVar('research_cancel', default=None)


def cancellation():
    return _cancel.get()


class _Cancellation(Event):
    """Let the owner signal live providers without competing for their pipes."""

    def __init__(self):
        super().__init__()
        self.lock = Lock()
        self.callbacks = set()

    @contextmanager
    def interruptible(self, callback):
        with self.lock:
            if self.is_set():
                raise KeyboardInterrupt
            self.callbacks.add(callback)
        try:
            yield
        finally:
            with self.lock:
                self.callbacks.discard(callback)

    def cancel(self):
        with self.lock:
            self.set()
            callbacks = list(self.callbacks)
        for callback in callbacks:
            callback()


def inline(steps):
    """Drive the same steps without a thread for ordinary synchronous tasks."""
    reply = None
    while True:
        try:
            call = steps.send(reply)
        except StopIteration as done:
            return done.value
        reply = Future()
        try:
            reply.set_result(call())
        except BaseException as error:
            reply.set_exception(error)


def group_jobs(controller, items, job, *, shared_role=None):
    """Run independent chains in a bounded window and return input order."""
    from .agent_models import grouped
    items = list(items)
    cfg = controller.config
    width = min(len(items), cfg.get('group_parallelism', 3))
    # A personal time limit is cumulative model time. Two requests in the
    # same seat must never both reserve the whole remaining time.
    if shared_role and cfg.get('agent_limits', {}).get(shared_role, {}).get('max_seconds'):
        width = 1
    if width < 2 or not grouped(cfg) or cfg.get('backend') == 'demo':
        return [inline(job(controller, item)) for item in items]

    controller.progress(f'[analysis] 共 {len(items)} 项独立工作 · 最多同时执行 {width} 项')
    cancel = _Cancellation()
    stopping = Event()
    pending = iter(enumerate(items))
    active = {}
    results = [None] * len(items)
    failure = None

    def resume(index, steps, reply=None):
        nonlocal failure
        try:
            call = steps.send(reply)
        except StopIteration as done:
            results[index] = done.value
        except Exception as exc:
            # Let calls already sent finish and commit. Admit no new work.
            if failure is None:
                failure = exc
                stopping.set()
        else:
            active[pool.submit(call)] = (index, steps)

    with ThreadPoolExecutor(max_workers=width, initializer=_cancel.set,
                            initargs=(cancel,), thread_name_prefix='research-model') as pool:
        try:
            while True:
                while failure is None and len(active) < width:
                    index, item = next(pending, (None, None))
                    if index is None:
                        break
                    # Assignment, phase and model choice belong to this turn.
                    local = copy(controller)
                    local.stopping = stopping
                    resume(index, job(local, item))
                if not active:
                    break
                # Keep the owner responsive to Ctrl+C on Windows as well.
                done, _ = wait(active, timeout=0.5, return_when=FIRST_COMPLETED)
                for reply in sorted(done, key=lambda f: active[f][0]):
                    index, steps = active.pop(reply)
                    resume(index, steps, reply)
        finally:
            cancel.cancel()
            for reply, (_, steps) in active.items():
                reply.cancel()
                steps.close()
    if failure is not None:
        raise failure
    return results
