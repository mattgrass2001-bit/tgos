"""Where does `rpm-ostree kargs --append=` put a word? It calls ostree_kernel_args_append() of libostree (kernel_arg_apply_patching() in its source), and so does this, with the base's own library.

    PYTHONHOME=BASE/usr BASE/usr/lib64/ld-linux-x86-64.so.2 --library-path BASE/usr/lib64 BASE/usr/bin/python3.15 -B last-word.py BASE/usr/lib64/libostree-1.so.1
"""
import ctypes
import sys

lib = ctypes.CDLL(sys.argv[1])
lib.ostree_kernel_args_from_string.restype = lib.ostree_kernel_args_to_string.restype = ctypes.c_void_p
WORD = "module_blacklist=ryzen_smu,nouveau"
for line in ("rw module_blacklist=nouveau quiet module_blacklist=ryzen_smu tgos.mode=protected", f"rw {WORD} quiet module_blacklist=ryzen_smu tgos.mode=protected"):
    args = ctypes.c_void_p(lib.ostree_kernel_args_from_string(line.encode()))
    lib.ostree_kernel_args_append(args, WORD.encode())
    print("before:", line, "\nafter: ", ctypes.string_at(lib.ostree_kernel_args_to_string(args)).decode())
