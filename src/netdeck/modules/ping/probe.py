"""Reachability probes: ICMP echo and TCP connect.

ICMP on Windows uses the ICMP helper API (`IcmpSendEcho`, `Icmp6SendEcho2`)
from iphlpapi.dll: it needs no admin rights and reports the reply status
directly, unlike the exit code of ping.exe (a gateway's "destination
unreachable" can count as success there). On Linux and macOS (development)
it uses unprivileged ICMP datagram sockets, with the system `ping` command as
a fallback.

All ICMP functions block; the monitor runs them in a thread pool.
Every probe returns the round-trip time in ms, or None when there was no reply.
"""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
from functools import cache

PAYLOAD = b"netdeck-ping-monitor-0123456789"


def icmp_probe(ip: str, timeout_s: float) -> float | None:
    version = ipaddress.ip_address(ip).version
    if sys.platform == "win32":
        return _win_icmp(ip, version, timeout_s)
    try:
        return _socket_icmp(ip, version, timeout_s)
    except PermissionError:
        return _ping_command(ip, version, timeout_s)


async def tcp_probe(ip: str, port: int, timeout_s: float) -> float | None:
    start = time.perf_counter()
    try:
        _, writer = await asyncio.wait_for(asyncio.open_connection(ip, port), timeout_s)
    except TimeoutError, OSError:
        return None
    rtt = (time.perf_counter() - start) * 1000
    writer.close()
    with contextlib.suppress(TimeoutError, OSError):
        await asyncio.wait_for(writer.wait_closed(), 1)
    return rtt


# Linux / macOS ---------------------------------------------------------------


def _checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\0"
    total = sum(struct.unpack(f"!{len(data) // 2}H", data))
    total = (total >> 16) + (total & 0xFFFF)
    total += total >> 16
    return ~total & 0xFFFF


@cache
def _icmp_packet(version: int) -> bytes:
    request_type = 8 if version == 4 else 128
    seq = os.getpid() & 0xFFFF
    header = struct.pack("!BBHHH", request_type, 0, 0, 0, seq)
    packet = header + PAYLOAD
    if version == 4:  # the kernel fills in the ICMPv6 checksum itself
        return struct.pack("!BBHHH", request_type, 0, _checksum(packet), 0, seq) + PAYLOAD
    return packet


def _socket_icmp(ip: str, version: int, timeout_s: float) -> float | None:
    family = socket.AF_INET if version == 4 else socket.AF_INET6
    proto = socket.IPPROTO_ICMP if version == 4 else socket.IPPROTO_ICMPV6
    reply_type = 0 if version == 4 else 129
    packet = _icmp_packet(version)
    with socket.socket(family, socket.SOCK_DGRAM, proto) as sock:
        start = time.perf_counter()
        deadline = start + timeout_s
        try:
            sock.sendto(packet, (ip, 0))
        except OSError:
            return None
        while True:
            remaining = deadline - time.perf_counter()
            if remaining <= 0:
                return None
            sock.settimeout(remaining)
            try:
                data, _ = sock.recvfrom(2048)
            except TimeoutError, OSError:
                return None
            # Datagram ICMP sockets on Linux return the ICMP message without the
            # IP header; macOS includes the IPv4 header.
            if version == 4 and len(data) >= 20 and data[0] >> 4 == 4:
                data = data[(data[0] & 0x0F) * 4 :]
            if len(data) >= 8 and data[0] == reply_type and data[8:] == PAYLOAD:
                return (time.perf_counter() - start) * 1000


def _ping_command(ip: str, version: int, timeout_s: float) -> float | None:
    exe = shutil.which("ping")
    if not exe:
        return None
    args = [exe, "-c", "1", "-W", str(max(1, round(timeout_s)))]
    if version == 6:
        args.insert(1, "-6")
    start = time.perf_counter()
    try:
        result = subprocess.run(args + [ip], capture_output=True, timeout=timeout_s + 2)
    except OSError, subprocess.TimeoutExpired:
        return None
    if result.returncode != 0:
        return None
    return (time.perf_counter() - start) * 1000


# Windows ---------------------------------------------------------------------

if sys.platform == "win32":  # pragma: no cover - exercised by the Windows CI
    import ctypes
    from ctypes import wintypes

    _iphlpapi = ctypes.WinDLL("iphlpapi.dll", use_last_error=True)
    _INVALID_HANDLE = wintypes.HANDLE(-1).value
    _IP_SUCCESS = 0

    class _IpOptionInformation(ctypes.Structure):
        _fields_ = [
            ("Ttl", ctypes.c_ubyte),
            ("Tos", ctypes.c_ubyte),
            ("Flags", ctypes.c_ubyte),
            ("OptionsSize", ctypes.c_ubyte),
            ("OptionsData", ctypes.c_void_p),
        ]

    class _IcmpEchoReply(ctypes.Structure):
        _fields_ = [
            ("Address", wintypes.ULONG),
            ("Status", wintypes.ULONG),
            ("RoundTripTime", wintypes.ULONG),
            ("DataSize", wintypes.USHORT),
            ("Reserved", wintypes.USHORT),
            ("Data", ctypes.c_void_p),
            ("Options", _IpOptionInformation),
        ]

    class _Ipv6AddressEx(ctypes.Structure):
        _pack_ = 1
        _fields_ = [
            ("sin6_port", wintypes.USHORT),
            ("sin6_flowinfo", wintypes.ULONG),
            ("sin6_addr", wintypes.USHORT * 8),
            ("sin6_scope_id", wintypes.ULONG),
        ]

    class _Icmpv6EchoReply(ctypes.Structure):
        _fields_ = [
            ("Address", _Ipv6AddressEx),
            ("Status", wintypes.ULONG),
            ("RoundTripTime", ctypes.c_uint),
        ]

    class _SockaddrIn6(ctypes.Structure):
        _fields_ = [
            ("sin6_family", ctypes.c_short),
            ("sin6_port", wintypes.USHORT),
            ("sin6_flowinfo", wintypes.ULONG),
            ("sin6_addr", ctypes.c_ubyte * 16),
            ("sin6_scope_id", wintypes.ULONG),
        ]

    _iphlpapi.IcmpCreateFile.restype = wintypes.HANDLE
    _iphlpapi.Icmp6CreateFile.restype = wintypes.HANDLE
    _iphlpapi.IcmpCloseHandle.argtypes = [wintypes.HANDLE]
    _iphlpapi.IcmpSendEcho.argtypes = [
        wintypes.HANDLE,
        wintypes.ULONG,
        ctypes.c_void_p,
        wintypes.WORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    _iphlpapi.IcmpSendEcho.restype = wintypes.DWORD
    _iphlpapi.Icmp6SendEcho2.argtypes = [
        wintypes.HANDLE,
        wintypes.HANDLE,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(_SockaddrIn6),
        ctypes.POINTER(_SockaddrIn6),
        ctypes.c_void_p,
        wintypes.WORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    _iphlpapi.Icmp6SendEcho2.restype = wintypes.DWORD

    class _IcmpHandle:
        """Per-thread Windows ICMP handle; closes when the worker thread exits."""

        def __init__(self, handle: int, close=_iphlpapi.IcmpCloseHandle) -> None:
            self.handle = handle
            self._close = close

        def __del__(self) -> None:
            if self.handle and self.handle != _INVALID_HANDLE:
                self._close(self.handle)
                self.handle = 0

    _thread_handles = threading.local()

    def _win_handle(version: int) -> int | None:
        attr = "v4" if version == 4 else "v6"
        holder = getattr(_thread_handles, attr, None)
        if holder is not None:
            return holder.handle
        handle = _iphlpapi.IcmpCreateFile() if version == 4 else _iphlpapi.Icmp6CreateFile()
        if handle == _INVALID_HANDLE:
            return None
        setattr(_thread_handles, attr, _IcmpHandle(handle))
        return handle

    def _win_icmp(ip: str, version: int, timeout_s: float) -> float | None:
        timeout_ms = max(1, int(timeout_s * 1000))
        data = ctypes.create_string_buffer(PAYLOAD, len(PAYLOAD))
        handle = _win_handle(version)
        if handle is None:
            return None
        if version == 4:
            reply_size = ctypes.sizeof(_IcmpEchoReply) + len(PAYLOAD) + 8 + 32
            reply = ctypes.create_string_buffer(reply_size)
            dest = int.from_bytes(socket.inet_aton(ip), sys.byteorder)
            count = _iphlpapi.IcmpSendEcho(
                handle, dest, data, len(PAYLOAD), None, reply, reply_size, timeout_ms
            )
            if count == 0:
                return None
            echo = _IcmpEchoReply.from_buffer(reply)
            if echo.Status != _IP_SUCCESS:
                return None
            return float(echo.RoundTripTime)

        reply_size = ctypes.sizeof(_Icmpv6EchoReply) + len(PAYLOAD) + 8 + 32
        reply = ctypes.create_string_buffer(reply_size)
        source = _SockaddrIn6()
        source.sin6_family = socket.AF_INET6
        dest6 = _SockaddrIn6()
        dest6.sin6_family = socket.AF_INET6
        addr = ipaddress.IPv6Address(ip.split("%")[0])
        ctypes.memmove(dest6.sin6_addr, addr.packed, 16)
        count = _iphlpapi.Icmp6SendEcho2(
            handle,
            None,
            None,
            None,
            ctypes.byref(source),
            ctypes.byref(dest6),
            data,
            len(PAYLOAD),
            None,
            reply,
            reply_size,
            timeout_ms,
        )
        if count == 0:
            return None
        echo = _Icmpv6EchoReply.from_buffer(reply)
        if echo.Status != _IP_SUCCESS:
            return None
        return float(echo.RoundTripTime)

else:

    def _win_icmp(ip: str, version: int, timeout_s: float) -> float | None:
        raise OSError("The Windows ICMP API is only available on Windows")
