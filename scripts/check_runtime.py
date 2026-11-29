"""Bound the CAD/numerical worker pools on the shared workshop Mac (same OCCT API as integrate.py)."""
import ctypes
import os

for name in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'VECLIB_MAXIMUM_THREADS'):
    os.environ[name] = '1'
pool = ctypes.CDLL('/Applications/FreeCAD.app/Contents/Resources/lib/libTKernel.dylib')._ZN14OSD_ThreadPool11DefaultPoolEi
pool.restype, pool.argtypes = ctypes.c_void_p, [ctypes.c_int]
pool(1)  # Must precede FreeCAD and the first boolean. Geometry and meshing tolerances are unchanged.
