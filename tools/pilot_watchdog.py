"""Windows parent watchdog for one gated pilot and its owned descendants.

No service process (including Ollama) is assigned to the job. Windows scheduling,
machine suspension and filesystem stalls preclude a real-time hard guarantee.
"""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import time


class WindowsRunClock:
    """Compare interrupt time (includes suspend) with working-state time."""
    def __init__(self):
        # QueryInterruptTime is exported by KernelBase on this Windows build;
        # kernel32 exposes QueryUnbiasedInterruptTime but not QueryInterruptTime.
        self.api = ctypes.WinDLL("KernelBase", use_last_error=True)
        pointer = ctypes.POINTER(ctypes.c_ulonglong)
        self.api.QueryInterruptTime.argtypes = [pointer]
        self.api.QueryInterruptTime.restype = None
        self.api.QueryUnbiasedInterruptTime.argtypes = [pointer]
        self.api.QueryUnbiasedInterruptTime.restype = wintypes.BOOL

    def read(self):
        elapsed, awake = ctypes.c_ulonglong(), ctypes.c_ulonglong()
        self.api.QueryInterruptTime(ctypes.byref(elapsed))
        if not self.api.QueryUnbiasedInterruptTime(ctypes.byref(awake)):
            raise ctypes.WinError(ctypes.get_last_error())
        return elapsed.value / 1e7, awake.value / 1e7


class TemporarySystemRequired:
    """Opt-in idle-sleep request; no display/away mode or power-plan changes."""
    def __init__(self):
        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        self.api.SetThreadExecutionState.argtypes = [wintypes.DWORD]
        self.api.SetThreadExecutionState.restype = wintypes.DWORD
        self.previous = None

    def acquire(self):
        previous = self.api.SetThreadExecutionState(0x80000001)
        if not previous:
            raise ctypes.WinError(ctypes.get_last_error())
        self.previous = previous

    def release(self):
        if self.previous is not None:
            if not self.api.SetThreadExecutionState(self.previous):
                raise ctypes.WinError(ctypes.get_last_error())
            self.previous = None


class KillOnCloseJob:
    def __init__(self):
        if os.name != "nt":
            raise RuntimeError("The reviewed pilot supervisor requires Windows")
        class Basic(ctypes.Structure):
            _fields_ = [("user", ctypes.c_longlong), ("job_user", ctypes.c_longlong),
                ("flags", wintypes.DWORD), ("min_ws", ctypes.c_size_t),
                ("max_ws", ctypes.c_size_t), ("active_limit", wintypes.DWORD),
                ("affinity", ctypes.c_size_t), ("priority", wintypes.DWORD),
                ("scheduling", wintypes.DWORD)]

        class Extended(ctypes.Structure):
            _fields_ = [("basic", Basic), ("io", ctypes.c_ulonglong * 6),
                ("process_memory", ctypes.c_size_t), ("job_memory", ctypes.c_size_t),
                ("peak_process", ctypes.c_size_t), ("peak_job", ctypes.c_size_t)]

        self.api = ctypes.WinDLL("kernel32", use_last_error=True)
        signatures = {
            "CreateJobObjectW": ([ctypes.c_void_p, wintypes.LPCWSTR], wintypes.HANDLE),
            "SetInformationJobObject": ([wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD], wintypes.BOOL),
            "AssignProcessToJobObject": ([wintypes.HANDLE, wintypes.HANDLE], wintypes.BOOL),
            "TerminateJobObject": ([wintypes.HANDLE, wintypes.UINT], wintypes.BOOL),
            "CloseHandle": ([wintypes.HANDLE], wintypes.BOOL),
        }
        for name, (args, result) in signatures.items():
            method = getattr(self.api, name)
            method.argtypes, method.restype = args, result
        self.handle = self.api.CreateJobObjectW(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        limits = Extended()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.api.SetInformationJobObject(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
            error = ctypes.WinError(ctypes.get_last_error())
            self.close()
            raise error

    def assign(self, process):
        if not self.api.AssignProcessToJobObject(self.handle, wintypes.HANDLE(int(process._handle))):
            raise ctypes.WinError(ctypes.get_last_error())

    def terminate(self):
        if not self.api.TerminateJobObject(self.handle, 124):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self.handle:
            if not self.api.CloseHandle(self.handle):
                raise ctypes.WinError(ctypes.get_last_error())
            self.handle = None


def supervise(command, root, *, max_seconds=900, evidence_seconds=10, keep_awake=False, cancel_check=None):
    """Child must wait for GO on stdin before creating any engine process.

    Parent terminates the whole job at max_seconds minus evidence_seconds.
    A 3-second process-reaping tolerance is recorded, never silently hidden.
    """
    started = time.monotonic()
    clock = WindowsRunClock()
    initial = previous = clock.read()
    cutoff_seconds = max_seconds - evidence_seconds
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    process = None
    job = KillOnCloseJob()  # Fail closed before starting inference.
    power_request = None
    record = {"status": "starting", "max_seconds": max_seconds,
              "cutoff_seconds": cutoff_seconds, "poll_interval_seconds": 1,
              "suspend_detection_threshold_seconds": 2,
              "observation_gap_threshold_seconds": 10,
              "idle_sleep_prevention_requested": keep_awake,
              "idle_sleep_prevention_activated": False,
              "classification_authority": "supervisor-result.json; interrupted child results are diagnostic only",
              "operational_reap_tolerance_seconds": 3, "hard_realtime_guarantee": False}
    try:
        if keep_awake:
            power_request = TemporarySystemRequired()
            power_request.acquire()
            record["idle_sleep_prevention_activated"] = True
        with (root / "pilot-console.log").open("wb") as log:
            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=log, stderr=log,
                creationflags=subprocess.CREATE_NO_WINDOW, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
            record["pid"] = process.pid
            job.assign(process)
            stop_reason = cancel_check() if cancel_check is not None else None
            if stop_reason:
                record.update(status='SUSPENDED_OR_INTERRUPTED',reason=str(stop_reason),model_failure_established=False)
                job.terminate()
                process.wait(timeout=3)
                record['returncode']=process.returncode
                return record
            # The worker has no permission to begin until job ownership is set.
            process.stdin.write(b"GO\n")
            process.stdin.flush()
            process.stdin.close()
            while True:
                current = clock.read()
                elapsed = current[0] - initial[0]
                awake_elapsed = current[1] - initial[1]
                gap = current[0] - previous[0]
                suspended = max(0, elapsed - awake_elapsed)
                previous = current
                record.update(elapsed_including_suspend_seconds=elapsed,
                    awake_elapsed_seconds=awake_elapsed, estimated_suspended_seconds=suspended,
                    largest_observation_gap_seconds=max(gap, record.get("largest_observation_gap_seconds", 0)))
                stop_reason = cancel_check() if cancel_check is not None else None
                if stop_reason:
                    record.update(status="SUSPENDED_OR_INTERRUPTED", reason=str(stop_reason),
                                  model_failure_established=False)
                    job.terminate()
                    process.wait(timeout=3)
                    record['returncode'] = process.returncode
                    break
                # Inspect clocks BEFORE accepting child exit: a child can finish
                # just after resume, which must not turn interruption into success.
                if suspended > 2 or gap > 10:
                    record.update(status="SUSPENDED_OR_INTERRUPTED",
                        reason="suspend_time_detected" if suspended > 2 else "supervisor_observation_gap",
                        model_failure_established=False)
                    job.terminate()
                    process.wait(timeout=3)
                    record["returncode"] = process.returncode
                    break
                if elapsed >= cutoff_seconds:
                    record["status"] = "watchdog_timeout"
                    job.terminate()
                    process.wait(timeout=3)
                    record["returncode"] = process.returncode
                    break
                if process.poll() is not None:
                    record.update(status="child_exited", returncode=process.returncode)
                    break
                try:
                    process.wait(timeout=min(1, cutoff_seconds - elapsed))
                except subprocess.TimeoutExpired:
                    pass
    except BaseException as exc:
        if isinstance(exc, KeyboardInterrupt):
            record.update(status="SUSPENDED_OR_INTERRUPTED", reason="user_cancelled",
                          model_failure_established=False)
        elif record["status"] != "SUSPENDED_OR_INTERRUPTED":
            record["status"] = "supervisor_error"
        record["error"] = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        try:
            job.close()  # Also kills descendants of an already-exited worker.
            if process and process.poll() is None:
                process.kill()
                process.wait(timeout=3)
        finally:
            try:
                if power_request is not None:
                    power_request.release()
                    record["idle_sleep_prevention_released"] = True
            finally:
                record["elapsed_before_persistence_seconds"] = time.monotonic() - started
                record["deadline_exceeded"] = max(record["elapsed_before_persistence_seconds"],
                    record.get("elapsed_including_suspend_seconds", 0)) > max_seconds
                (root / "supervisor-result.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
    return record
