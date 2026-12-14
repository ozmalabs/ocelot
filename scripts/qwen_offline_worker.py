"""Linux network isolation for independent Ocelot evaluators."""
import ctypes
import errno


def deny_network():
    """Install an inherited syscall filter before executing the evaluator."""
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.argtypes = [ctypes.c_uint32]
    lib.seccomp_init.restype = ctypes.c_void_p
    lib.seccomp_release.argtypes = [ctypes.c_void_p]
    lib.seccomp_release.restype = None
    lib.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    lib.seccomp_syscall_resolve_name.restype = ctypes.c_int
    lib.seccomp_rule_add.argtypes = [
        ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint,
    ]
    lib.seccomp_load.argtypes = [ctypes.c_void_p]

    allow = 0x7FFF0000  # SCMP_ACT_ALLOW
    denied = 0x00050000 | errno.EPERM  # SCMP_ACT_ERRNO(EPERM)
    context = lib.seccomp_init(allow)
    if not context:
        raise RuntimeError("Could not initialize evaluator network filter")
    try:
        for name in (b"socket", b"socketpair", b"connect", b"io_uring_setup"):
            syscall = lib.seccomp_syscall_resolve_name(name)
            if syscall < 0 or lib.seccomp_rule_add(context, denied, syscall, 0) != 0:
                raise RuntimeError(f"Could not block evaluator syscall {name.decode()}")
        if lib.seccomp_load(context) != 0:
            raise RuntimeError("Could not apply evaluator network filter")
    finally:
        lib.seccomp_release(context)
