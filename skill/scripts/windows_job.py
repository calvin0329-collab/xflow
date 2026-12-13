"""Start a Windows vendor tree only after assigning its launcher to a job."""
import ctypes
from ctypes.wintypes import BOOL, DWORD, HANDLE
import subprocess
import sys


def run(argv, work, prompt, out, err, timeout):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateJobObjectW
    create.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p]
    create.restype = HANDLE
    assign = kernel.AssignProcessToJobObject
    assign.argtypes = [HANDLE, HANDLE]
    assign.restype = BOOL
    terminate = kernel.TerminateJobObject
    terminate.argtypes = [HANDLE, DWORD]
    terminate.restype = BOOL
    job = create(None, None)
    if not job:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        # The one-byte handshake prevents even a fast .cmd shim spawning outside the job.
        launcher = [sys.executable, "-I", "-S", __file__, str(prompt), *argv]
        with subprocess.Popen(launcher, cwd=work, stdin=subprocess.PIPE,
                              stdout=out, stderr=err) as child:
            if not assign(job, int(child._handle)):
                raise ctypes.WinError(ctypes.get_last_error())
            child.stdin.write(b"1")
            child.stdin.close()
            expired = False
            try:
                child.wait(timeout)
            except subprocess.TimeoutExpired:
                expired = True
            finally:
                # Stop helpers even after normal CLI exit, before taking the final snapshot.
                if not terminate(job, 2):
                    error = ctypes.get_last_error()
                    child.kill()
                    raise ctypes.WinError(error)
            return child.wait(), expired
    finally:
        kernel.CloseHandle(HANDLE(job))


if __name__ == "__main__":
    if sys.stdin.buffer.read(1) != b"1":
        sys.exit(3)
    with open(sys.argv[1], "rb") as source:
        sys.exit(subprocess.call(sys.argv[2:], stdin=source, stdout=sys.stdout, stderr=sys.stderr))
