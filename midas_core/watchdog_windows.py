"""Read the task owner's sealed setting and poll Task Scheduler. No administrative rights."""
import base64
import ctypes
import os
import subprocess


def protected_url():
    import winreg

    class Blob(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as key:
        value, _ = winreg.QueryValueEx(key, "MIDAS_HEALTHCHECKS_URL")
    if not value.startswith("dpapi:"):
        raise ValueError("Missing protected check")
    data = base64.b64decode(value[6:], validate=True)
    buf = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.addressof(buf))
    result = Blob()
    # CRYPTPROTECT_UI_FORBIDDEN. Never prompt from a scheduled task.
    if not ctypes.windll.crypt32.CryptUnprotectData(
            ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise ValueError("Cannot open protected check")
    try:
        return ctypes.string_at(result.data, result.size).decode("ascii")
    finally:
        ctypes.memset(result.data, 0, result.size)
        ctypes.windll.kernel32.LocalFree(ctypes.c_void_p(result.data))


# The child only queries task status. No user input or credential is interpolated.
_QUERY = r"""
$ErrorActionPreference = 'Stop'
$timer = [Diagnostics.Stopwatch]::StartNew()
try {
    $scheduler = New-Object -ComObject Schedule.Service
    $scheduler.Connect()
    $folder = $scheduler.GetFolder('\')
    $names = @('Midas Forward preopen', 'Midas Forward news', 'Midas Forward observe',
               'Midas Forward daily', 'Midas PaperTrade Monitor')
    do {
        $state = 'ready'
        if ($requireGuard -and $folder.GetTask('Midas Critical Watchdog').State -ne 4) {
            $state = 'failed'
        }
        foreach ($name in $names) {
            $job = $folder.GetTask($name)
            if (!$job.Enabled -or $job.State -notin @(3,4) -or
                ($job.State -eq 3 -and $job.LastTaskResult -ne 0)) {
                $state = 'failed'
                break
            }
            if ($state -eq 'ready' -and $job.State -eq 4 -and $name -eq 'Midas Forward observe') {
                $state = 'observing'
            }
        }
        [Console]::WriteLine($state)
        if (!$guard) { break }
        Start-Sleep -Milliseconds 1500
    } while ($timer.Elapsed.TotalSeconds -lt 55)
} catch { [Console]::WriteLine('failed') }
"""


def task_states(guard, *, require_guard=False):
    shell = os.path.join(os.environ["SystemRoot"], r"System32\WindowsPowerShell\v1.0\powershell.exe")
    command = (("$guard=$true;" if guard else "$guard=$false;")
               + ("$requireGuard=$true;" if require_guard else "$requireGuard=$false;") + _QUERY)
    env = {k: os.environ[k] for k in ("SystemRoot", "TEMP", "TMP", "USERPROFILE", "LOCALAPPDATA", "APPDATA")}
    with subprocess.Popen([shell, "-NoProfile", "-NonInteractive", "-Command", command],
                          env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL, text=True, creationflags=subprocess.CREATE_NO_WINDOW) as child:
        yield from child.stdout
        if child.wait():
            yield "failed"
