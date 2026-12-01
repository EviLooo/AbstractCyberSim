"""Real process-tree tests with inert Python fixtures; no model or engine."""
import ctypes
from ctypes import wintypes
import os
import sys
import time
import json
import subprocess
import io

import pytest

from tools.pilot_watchdog import supervise
from tools import pilot_watchdog as watchdog


def process_is_running(pid):
    api = ctypes.WinDLL('kernel32', use_last_error=True)
    api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.OpenProcess.restype = wintypes.HANDLE
    api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = api.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE only
    if not handle:
        assert ctypes.get_last_error() == 87  # PID no longer exists.
        return False
    try:
        return api.WaitForSingleObject(handle, 0) == 258  # WAIT_TIMEOUT
    finally:
        api.CloseHandle(handle)


@pytest.mark.skipif(os.name != 'nt', reason='Windows Job Object supervision')
@pytest.mark.parametrize('exit_early', [False, True], ids=['blocked-event-loop', 'orphan-on-exit'])
def test_watchdog_owns_and_stops_entire_fixture_tree(tmp_path, exit_early):
    child_code = "import time; time.sleep(60)"
    worker = (
        "import subprocess,sys,pathlib,time; "
        "assert sys.stdin.readline().strip()=='GO'; "
        "child=subprocess.Popen([sys.executable,'-c',sys.argv[2]]); "
        "pathlib.Path(sys.argv[1]).write_text(str(child.pid)); "
        + ("sys.exit(0)" if exit_early else "time.sleep(60)")
    )
    pid_file = tmp_path/'descendant.pid'
    started = time.monotonic()
    result = supervise([sys.executable,'-c',worker,str(pid_file),child_code], tmp_path,
                       max_seconds=2, evidence_seconds=0.2)
    assert time.monotonic()-started < 5  # Declared cutoff plus 3s reaping tolerance.
    assert result['status'] == ('child_exited' if exit_early else 'watchdog_timeout')
    assert not process_is_running(result['pid'])
    descendant = int(pid_file.read_text())
    # Job termination is asynchronous at the kernel boundary; allow its declared tolerance.
    reap_until = time.monotonic()+3
    while process_is_running(descendant) and time.monotonic() < reap_until:
        time.sleep(0.02)
    assert not process_is_running(descendant)
    assert time.monotonic()-started < 5
    assert (tmp_path/'supervisor-result.json').is_file()


def mocked_supervisor(monkeypatch, samples, *, finish=False, interrupt=False):
    """No process, power request or clock API is used by these fixtures."""
    events = []

    class Clock:
        def read(self):
            if len(samples) > 1:
                return samples.pop(0)
            return samples[0]

    class Process:
        pid = 12345
        returncode = None

        def __init__(self):
            self.stdin = io.BytesIO()

        def poll(self):
            return self.returncode

        def wait(self, timeout):
            events.append(('wait', timeout))
            if interrupt:
                raise KeyboardInterrupt()
            if self.returncode is not None:
                return self.returncode
            if finish:
                self.returncode = 0
                return 0
            raise subprocess.TimeoutExpired('mock', timeout)

        def kill(self):
            events.append('process_killed')
            self.returncode = 124

    process = Process()

    class Job:
        def assign(self, child):
            assert child is process
            events.append('assigned')
        def terminate(self):
            events.append('job_terminated')
            process.returncode = 124
        def close(self):
            events.append('job_closed')
            process.returncode = process.returncode if process.returncode is not None else 124

    class Power:
        def acquire(self):
            events.append('power_acquired')
        def release(self):
            events.append('power_released')

    monkeypatch.setattr(watchdog, 'WindowsRunClock', Clock)
    monkeypatch.setattr(watchdog, 'KillOnCloseJob', Job)
    monkeypatch.setattr(watchdog, 'TemporarySystemRequired', Power)
    monkeypatch.setattr(watchdog.subprocess, 'Popen', lambda *args, **kwargs: process)
    return events


@pytest.mark.parametrize('finish', [False, True], ids=['running-at-resume','exited-at-resume'])
def test_simulated_suspend_overrun_is_environmental_receipt(tmp_path, monkeypatch, finish):
    events = mocked_supervisor(monkeypatch, [(0,0),(0,0),(4016,430)], finish=finish)
    result = supervise(['mock-child'], tmp_path)
    saved = json.loads((tmp_path/'supervisor-result.json').read_text())
    assert result['status'] == saved['status'] == 'SUSPENDED_OR_INTERRUPTED'
    assert result['reason'] == 'suspend_time_detected'
    assert result['deadline_exceeded'] and result['estimated_suspended_seconds'] == 3586
    assert result['model_failure_established'] is False
    assert 'job_terminated' in events and 'job_closed' in events
    assert 'power_acquired' not in events
    assert all(timeout <= 3 for kind, timeout in (e for e in events if isinstance(e, tuple)))


def test_observation_gap_is_not_asserted_as_confirmed_sleep(tmp_path, monkeypatch):
    mocked_supervisor(monkeypatch, [(0,0),(0,0),(30,30)])
    result = supervise(['mock-child'],tmp_path)
    assert result['status'] == 'SUSPENDED_OR_INTERRUPTED'
    assert result['reason'] == 'supervisor_observation_gap'
    assert result['estimated_suspended_seconds'] == 0


def test_awake_deadline_still_terminates_job(tmp_path, monkeypatch):
    events = mocked_supervisor(monkeypatch, [(0,0),(0,0),(1,1),(1.9,1.9)])
    result = supervise(['mock-child'],tmp_path,max_seconds=2,evidence_seconds=.2)
    assert result['status'] == 'watchdog_timeout'
    assert 'job_terminated' in events
    assert all(timeout <= 1 for kind, timeout in (e for e in events if isinstance(e, tuple)) if timeout != 3)


def test_normal_exit_and_default_power_behavior(tmp_path, monkeypatch):
    events = mocked_supervisor(monkeypatch, [(0,0),(0,0),(.2,.2)], finish=True)
    result = supervise(['mock-child'],tmp_path)
    assert result['status'] == 'child_exited' and result['returncode'] == 0
    assert result['idle_sleep_prevention_requested'] is False
    assert 'power_acquired' not in events and 'job_closed' in events


@pytest.mark.parametrize('interrupt', [False,True])
def test_opt_in_power_scope_released_on_exit_or_cancel(tmp_path, monkeypatch, interrupt):
    events = mocked_supervisor(monkeypatch, [(0,0),(0,0),(.2,.2)],finish=True,interrupt=interrupt)
    if interrupt:
        with pytest.raises(KeyboardInterrupt):
            supervise(['mock-child'],tmp_path,keep_awake=True)
        saved = json.loads((tmp_path/'supervisor-result.json').read_text())
        assert saved['status'] == 'SUSPENDED_OR_INTERRUPTED' and saved['reason'] == 'user_cancelled'
    else:
        saved = supervise(['mock-child'],tmp_path,keep_awake=True)
    assert events.index('power_acquired') < events.index('assigned')
    assert events.index('job_closed') < events.index('power_released')
    assert saved['idle_sleep_prevention_released'] is True


def test_windows_power_request_uses_only_system_flag_and_restores_state(monkeypatch):
    # Never instantiate the Windows API wrapper: simulate the function directly.
    calls = []
    class API:
        def SetThreadExecutionState(self, flags):
            calls.append(flags)
            return 0x80000000
    request = object.__new__(watchdog.TemporarySystemRequired)
    request.api, request.previous = API(), None
    request.acquire()
    request.release()
    assert calls == [0x80000001,0x80000000]  # No display or away-mode request.


def test_keep_awake_flag_in_preview_does_not_request_power(monkeypatch, capsys):
    from tools import run_hierarchy_llm_pilot as pilot
    monkeypatch.setattr(sys, 'argv', ['run_hierarchy_llm_pilot.py','--keep-awake'])
    monkeypatch.setattr(pilot, 'supervise', lambda *a, **k: pytest.fail('Preview must not supervise or request power'))
    pilot.main()
    assert json.loads(capsys.readouterr().out)['status'] == 'preview_only'
