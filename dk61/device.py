"""Windows HID access using only the standard library."""
import ctypes
import struct
import uuid
from ctypes import wintypes

from . import protocol as p

EXPECTED_MODEL_ID = 656801823      # "DK61(Bluetooth5.1)" in GK6X's model list
USB_MATCH = "vid_1ea7&pid_0907&mi_01"

GENERIC_READ_WRITE = 0xC0000000
SHARE_READ_WRITE = 3
OPEN_EXISTING = 3
FLAG_OVERLAPPED = 0x40000000
ERROR_IO_PENDING = 997
WAIT_OBJECT_0 = 0
INVALID_HANDLE = ctypes.c_void_p(-1).value

kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
cfgmgr32 = ctypes.WinDLL("cfgmgr32")


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD),
                ("hEvent", wintypes.HANDLE)]


kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                                 ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD,
                                 wintypes.HANDLE]
kernel32.CreateEventW.restype = wintypes.HANDLE
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL,
                                  wintypes.LPCWSTR]
for _name in ("ReadFile", "WriteFile"):
    getattr(kernel32, _name).argtypes = [
        wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p,
        ctypes.POINTER(OVERLAPPED)]
kernel32.GetOverlappedResult.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(OVERLAPPED), ctypes.POINTER(wintypes.DWORD),
    wintypes.BOOL]
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.CancelIoEx.argtypes = [wintypes.HANDLE, ctypes.POINTER(OVERLAPPED)]
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


def find_path():
    """Path of the keyboard's control interface."""
    hid_guid = (ctypes.c_byte * 16).from_buffer_copy(
        uuid.UUID("4d1e55b2-f16f-11cf-88cb-001111000030").bytes_le)
    size = wintypes.ULONG()
    if cfgmgr32.CM_Get_Device_Interface_List_SizeW(
            ctypes.byref(size), hid_guid, None, 0):
        raise IOError("could not list HID devices")
    buffer = ctypes.create_unicode_buffer(size.value)
    if cfgmgr32.CM_Get_Device_Interface_ListW(hid_guid, None, buffer, size, 0):
        raise IOError("could not list HID devices")
    matches = [path for path in buffer[:].split("\0") if USB_MATCH in path.lower()]
    if len(matches) != 1:
        raise IOError(f"expected one DK61 on USB, found {len(matches)}. "
                      "Check that it is plugged in with the cable.")
    return matches[0]


class Keyboard:
    def __init__(self, timeout_ms=1500):
        self.timeout_ms = timeout_ms
        self.verified = False
        self.handle = kernel32.CreateFileW(
            find_path(), GENERIC_READ_WRITE, SHARE_READ_WRITE, None,
            OPEN_EXISTING, FLAG_OVERLAPPED, None)
        if self.handle == INVALID_HANDLE:
            raise ctypes.WinError(ctypes.get_last_error())

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        kernel32.CloseHandle(self.handle)

    def _io(self, function, buffer):
        event = kernel32.CreateEventW(None, True, False, None)
        overlapped = OVERLAPPED(hEvent=event)
        done = wintypes.DWORD()
        try:
            if not function(self.handle, buffer, len(buffer), None,
                            ctypes.byref(overlapped)):
                error = ctypes.get_last_error()
                if error != ERROR_IO_PENDING:
                    raise ctypes.WinError(error)
            if kernel32.WaitForSingleObject(event, self.timeout_ms) != WAIT_OBJECT_0:
                kernel32.CancelIoEx(self.handle, ctypes.byref(overlapped))
                # Wait for the cancel to finish before the buffers are freed.
                kernel32.GetOverlappedResult(
                    self.handle, ctypes.byref(overlapped), ctypes.byref(done), True)
                raise TimeoutError("the keyboard did not respond")
            if not kernel32.GetOverlappedResult(
                    self.handle, ctypes.byref(overlapped), ctypes.byref(done), False):
                raise ctypes.WinError(ctypes.get_last_error())
            return done.value
        finally:
            kernel32.CloseHandle(event)

    def _exchange(self, report):
        """Send one report and return the matching reply packet."""
        self._io(kernel32.WriteFile,
                 ctypes.create_string_buffer(report, len(report)))
        for _ in range(16):    # skip unrelated messages from the keyboard
            incoming = ctypes.create_string_buffer(p.REPORT_LEN)
            length = self._io(kernel32.ReadFile, incoming)
            raw = incoming.raw[:length]
            if len(raw) > 1 and raw[1] == report[1]:
                return p.parse_reply(raw)
        raise IOError("no matching reply from the keyboard")

    def send(self, command, sub=0, payload=b"", data_type=0):
        if command != p.CMD_INFO and not self.verified:
            raise p.BlockedCommand("identify() must succeed before any change")
        reply = None
        for report in p.build_reports(command, sub, payload, data_type):
            reply = self._exchange(report)
        return reply

    def _info(self, sub):
        reply = self.send(p.CMD_INFO, sub)
        if reply[1] != sub or reply[2] != 1:
            raise IOError(f"info query 0x{sub:02X} was not accepted")
        return reply[8:]

    def identify(self):
        """Read the IDs and unlock changes only for the expected model."""
        buffers = self._info(p.INFO_INIT_BUFFERS)    # must be first
        firmware, minor, major = struct.unpack_from("<IBB", self._info(p.INFO_FIRMWARE))
        model, = struct.unpack_from("<I", self._info(p.INFO_MODEL))
        self.verified = model == EXPECTED_MODEL_ID
        return {"model_id": model, "firmware_id": firmware,
                "version": f"{major}.{minor}", "supported": self.verified,
                "key_slots": buffers[0] * buffers[1]}    # size of a key table
