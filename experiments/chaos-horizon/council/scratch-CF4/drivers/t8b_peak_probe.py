import ctypes
class PMC(ctypes.Structure):
    _fields_ = [("cb", ctypes.c_ulong), ("PageFaultCount", ctypes.c_ulong),
                ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t),
                ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
                ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
print("sizeof PMC", ctypes.sizeof(PMC))
# as in run.py (no restype/argtypes)
pmc = PMC(); pmc.cb = ctypes.sizeof(PMC)
h = ctypes.windll.kernel32.GetCurrentProcess()
ok = ctypes.windll.psapi.GetProcessMemoryInfo(h, ctypes.byref(pmc), pmc.cb)
print("as in run.py: ok=", ok, "err=", ctypes.windll.kernel32.GetLastError(), "peak_MB=", pmc.PeakWorkingSetSize / 2**20)
# same call with the pseudo-handle typed as a pointer-sized value
ctypes.windll.kernel32.GetCurrentProcess.restype = ctypes.c_void_p
pmc2 = PMC(); pmc2.cb = ctypes.sizeof(PMC)
h2 = ctypes.windll.kernel32.GetCurrentProcess()
ok2 = ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(h2), ctypes.byref(pmc2), pmc2.cb)
print("typed handle: ok=", ok2, "peak_MB=", round(pmc2.PeakWorkingSetSize / 2**20, 1))
