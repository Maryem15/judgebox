"""Give freed memory back to the operating system.

Small hosting plans stop the whole server when it goes over its memory allowance (512 MB on
Render's free plan). Python and the C allocator keep freed memory around for reuse, so after
a big job (loading the starter problems, running a memory-hungry submission) the server can
look much bigger than it is. Calling this after such jobs keeps the real size visible.
"""

import ctypes
import gc


def release_memory() -> None:
    gc.collect()
    try:
        ctypes.CDLL("libc.so.6").malloc_trim(0)
    except (OSError, AttributeError):  # not glibc (e.g. macOS): nothing to trim
        pass
