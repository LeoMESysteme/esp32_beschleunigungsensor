"""Minimal ctypes driver for the ngspice shared library that ships with KiCad 8.0.9.

There is no ngspice.exe on this machine. The DLL is driven through the ngspice
shared API: ngSpice_Init with callbacks, ngSpice_Circ to load a netlist, ngSpice_Command
to run it, then ngGet_Vec_Info to read the vectors of the current plot.
"""
import ctypes as C
import os
from pathlib import Path

import numpy as np

KICAD = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "KiCad 8.0.9"
DLL = Path(os.environ.get("NGSPICE_DLL", KICAD / "bin" / "ngspice.dll"))


class _VecInfo(C.Structure):
    _fields_ = [("v_name", C.c_char_p), ("v_type", C.c_int), ("v_flags", C.c_short),
                ("v_realdata", C.POINTER(C.c_double)), ("v_compdata", C.c_void_p),
                ("v_length", C.c_int)]


_SendChar = C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)
_SendStat = C.CFUNCTYPE(C.c_int, C.c_char_p, C.c_int, C.c_void_p)
_Exit = C.CFUNCTYPE(C.c_int, C.c_int, C.c_bool, C.c_bool, C.c_int, C.c_void_p)
_Data = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_int, C.c_int, C.c_void_p)
_Init = C.CFUNCTYPE(C.c_int, C.c_void_p, C.c_int, C.c_void_p)
_BGT = C.CFUNCTYPE(C.c_int, C.c_bool, C.c_int, C.c_void_p)


class NgSpice:
    def __init__(self, verbose=False):
        os.add_dll_directory(str(DLL.parent))
        self.lib = C.CDLL(str(DLL))
        self.verbose = verbose
        self.log = []
        self._cbs = (_SendChar(self._char), _SendStat(lambda *a: 0), _Exit(self._exit),
                     _Data(lambda *a: 0), _Init(lambda *a: 0), _BGT(lambda *a: 0))
        self.lib.ngSpice_Init(*self._cbs, None)
        self.lib.ngGet_Vec_Info.restype = C.POINTER(_VecInfo)
        self.lib.ngSpice_CurPlot.restype = C.c_char_p
        self.lib.ngSpice_AllVecs.restype = C.POINTER(C.c_char_p)

    def _char(self, s, ident, user):
        t = s.decode(errors="replace")
        self.log.append(t)
        if self.verbose or "rror" in t:
            print(t)
        return 0

    def _exit(self, status, unload, quit_, ident, user):
        self.log.append(f"exit {status}")
        return 0

    def cmd(self, c):
        return self.lib.ngSpice_Command(c.encode())

    def run(self, netlist):
        """Load a netlist (str) and run its analyses. Returns {plot: {vec: ndarray}}."""
        self.cmd("destroy all")
        self.cmd("remcirc")
        self.log.clear()
        lines = [l for l in netlist.splitlines() if l.strip()]
        if lines[-1].strip().lower() != ".end":
            lines.append(".end")
        arr = (C.c_char_p * (len(lines) + 1))(*[l.encode() for l in lines], None)
        if self.lib.ngSpice_Circ(arr):
            raise RuntimeError("netlist rejected:\n" + "".join(self.log[-20:]))
        if any("rror" in l for l in self.log):
            raise RuntimeError("netlist error:\n" + "\n".join(self.log[-20:]))
        self.cmd("run")
        if any(("rror" in l and "no error" not in l.lower()) or "singular" in l or "aborted" in l
               for l in self.log):
            raise RuntimeError("simulation failed:\n" + "\n".join(self.log[-30:]))
        return self.plot()

    def plot(self, name=None):
        name = name or self.lib.ngSpice_CurPlot().decode()
        out = {}
        vecs = self.lib.ngSpice_AllVecs(name.encode())
        i = 0
        while vecs[i]:
            v = vecs[i].decode()
            info = self.lib.ngGet_Vec_Info(f"{name}.{v}".encode())
            if info and info.contents.v_realdata:
                n = info.contents.v_length
                out[v.lower()] = np.ctypeslib.as_array(info.contents.v_realdata, shape=(n,)).copy()
            elif info and info.contents.v_compdata:
                n = info.contents.v_length
                raw = np.ctypeslib.as_array(C.cast(info.contents.v_compdata, C.POINTER(C.c_double)), shape=(2 * n,))
                z = raw[0::2] + 1j * raw[1::2]
                out[v.lower()] = z.real.copy() if v.lower() == "frequency" else z.copy()
            i += 1
        return out
