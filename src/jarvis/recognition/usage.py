"""Owned child only: monotonic wall time and Linux per-PID CPU before reap."""
import os
import signal
from pathlib import Path
import time


CPU_SECONDS = 60
THREADS = 2


class ChildUsage:
    def __init__(self, child):
        self.child, self.started = child, time.monotonic()
        self.ended, self.cpu, self.peak = None, None, None
        self.final = False
        self.sample_reason = 'not_sampled'
        self.linux = (os.name == 'posix' and Path('/proc/self/stat').exists()
                      and all(hasattr(os,n) for n in ('waitid','WNOWAIT','P_PID')))

    def sample(self):
        try:
            # comm can contain spaces/parentheses. CPU fields start after its last ')'.
            fields = Path(f'/proc/{self.child.pid}/stat').read_text().rsplit(')',1)[1].split()
            ticks = os.sysconf('SC_CLK_TCK')
            self.cpu = (int(fields[11])/ticks, int(fields[12])/ticks)
        except (OSError, ValueError, IndexError, AttributeError):
            self.sample_reason = 'proc_sample_unavailable'
            return False
        self.sample_reason = 'sampled'
        try:
            lines = Path(f'/proc/{self.child.pid}/status').read_text().splitlines()
            peak = next((int(line.split()[1]) for line in lines if line.startswith('VmHWM:')), None)
            if peak is not None:
                self.peak = max(self.peak or 0,peak)
        except (OSError, ValueError, IndexError, AttributeError):
            pass
        return True

    def poll(self):
        if self.child.returncode is not None:
            if self.ended is None:
                self.ended = time.monotonic()
                if not self.final:
                    self.sample_reason = 'child_already_reaped'
            return self.child.returncode
        if self.linux:
            # WNOWAIT leaves an exited child inspectable in /proc. Popen.wait is
            # still the sole reaper; no process-wide RUSAGE_CHILDREN attribution.
            try:
                exited = os.waitid(os.P_PID,self.child.pid,os.WEXITED|os.WNOHANG|os.WNOWAIT)
                sampled = self.sample()
                if not exited:
                    return None
                self.final = sampled
                result = self.child.wait()
            except (ChildProcessError, OSError):
                self.linux = False
                self.sample_reason = 'wait_observation_unavailable'
                result = self.child.poll()
        else:
            self.sample()
            result = self.child.poll()
        if result is not None:
            self.ended = time.monotonic()
        return result

    def reap(self):
        if self.poll() is None:
            # Popen.kill may poll/reap first on POSIX. Preserve the zombie until
            # the final /proc sample; we own this child and never use a shared PID.
            if self.linux:
                try:
                    os.kill(self.child.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            else:
                self.child.kill()
            while self.poll() is None:
                time.sleep(.005)
        self.child.wait()

    def document(self):
        code = self.child.returncode
        return {'child_wall_seconds':round((self.ended or time.monotonic())-self.started,4),
                'child_cpu_user_seconds':self.cpu[0] if self.cpu else None,
                'child_cpu_system_seconds':self.cpu[1] if self.cpu else None,
                'child_cpu_seconds':round(sum(self.cpu),4) if self.cpu else None,
                'child_cpu_method':'linux_proc_pid_stat' if self.cpu else 'unavailable',
                'child_cpu_sample_status':'final' if self.final else 'partial' if self.cpu is not None else 'unavailable',
                'child_cpu_sample_reason':self.sample_reason,
                'child_cpu_final':self.final, 'sampled_peak_rss_kib':self.peak,
                'exit_code':code, 'signal':-code if code is not None and code < 0 and os.name=='posix' else None,
                'cpu_limit_seconds':CPU_SECONDS if os.name=='posix' else None, 'threads':THREADS}
