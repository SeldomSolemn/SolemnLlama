#!/usr/bin/env python3
"""evict.py <file>...  drop the files from the page cache (no root needed), so the next load reads them from disk."""
import os, sys
for p in sys.argv[1:]:
    fd = os.open(p, os.O_RDONLY); os.fsync(fd); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
