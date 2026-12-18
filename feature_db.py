"""Minimal Redis RESP client: stdlib only, bounded responses and socket timeouts."""
import os
import re
import socket


def bias(feature_key):
    if not isinstance(feature_key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", feature_key):
        raise ValueError("feature_key must contain 1..64 letters, digits, underscores or hyphens")
    if not os.getenv("REDIS_HOST"):
        raise ValueError("feature database is not configured")
    def command(stream, *args):
        parts = [str(a).encode() for a in args]
        stream.write(b"*%d\r\n" % len(parts) + b"".join(b"$%d\r\n" % len(p) + p + b"\r\n" for p in parts))
        stream.flush()
        line = stream.readline(4096)
        if line.startswith(b"+"):
            return line[1:-2]
        if line == b"$-1\r\n":
            return None
        if line.startswith(b"$"):
            size = int(line[1:-2])
            if not 0 <= size <= 128:
                raise RuntimeError("invalid feature size")
            data = stream.read(size)
            if stream.read(2) != b"\r\n":
                raise RuntimeError("invalid feature response")
            return data
        raise RuntimeError("feature database rejected request")
    with socket.create_connection((os.environ["REDIS_HOST"], int(os.getenv("REDIS_PORT", "6379"))), timeout=2) as conn:
        with conn.makefile("rwb") as stream:
            command(stream, "AUTH", os.environ.get("REDIS_USERNAME", "default"), os.environ["REDIS_PASSWORD"])
            value = command(stream, "GET", f"mnist:{feature_key}:bias")
    return float(value) if value is not None else 0.0
