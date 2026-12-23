#!/usr/bin/env python3
"""evict.py <file>...: drop the files' pages from the page cache (clean pages of your own files, no root needed),
so that a round starts with the n-gram table as it is for text the server has not produced before."""
import os, sys
for f in sys.argv[1:]:
    fd = os.open(f, os.O_RDONLY); os.posix_fadvise(fd, 0, 0, os.POSIX_FADV_DONTNEED); os.close(fd)
