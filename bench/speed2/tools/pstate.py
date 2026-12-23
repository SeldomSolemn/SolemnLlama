#!/usr/bin/env python3
"""pstate.py <none|standard|min_sclk|min_mclk|peak> [command ...]

Asks amdgpu for a "stable power state" on a context of its own and holds it while the command runs (or reports what
is set when no command is given). This is the request RADV makes for profiling (AMDGPU_CTX_OP_SET_STABLE_PSTATE). It
needs no root, applies to the whole card while the context lives, and ends when this process exits.
"""
import fcntl, os, struct, subprocess, sys

IOCTL_CTX = 0xC0106442          # DRM_IOWR(DRM_COMMAND_BASE + DRM_AMDGPU_CTX, union drm_amdgpu_ctx), 16 bytes
ALLOC, FREE, GET, SET = 1, 2, 5, 6
MODES = {'none': 0, 'standard': 1, 'min_sclk': 2, 'min_mclk': 3, 'peak': 4}

def ctx(fd, op, flags=0, ctx_id=0):
    buf = bytearray(struct.pack('IIIi', op, flags, ctx_id, 0))
    fcntl.ioctl(fd, IOCTL_CTX, buf)
    return struct.unpack('II', buf[:8])

mode = sys.argv[1]
fd = os.open(os.environ.get('DRM_NODE', '/dev/dri/renderD128'), os.O_RDWR)
cid = ctx(fd, ALLOC)[0]
print(f"pstate: was {ctx(fd, GET, 0, cid)[0]}", file=sys.stderr)
if mode != 'get':
    ctx(fd, SET, MODES[mode], cid)
    print(f"pstate: set {mode}, now {ctx(fd, GET, 0, cid)[0]}", file=sys.stderr)
rc = subprocess.call(sys.argv[2:]) if len(sys.argv) > 2 else 0
ctx(fd, FREE, 0, cid)
sys.exit(rc)
