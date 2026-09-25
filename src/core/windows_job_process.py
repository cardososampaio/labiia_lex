"""Small Windows ``CreateProcessW`` wrapper bound to a private Job Object.

The queue only needs a narrow part of :class:`subprocess.Popen`: a binary
``stdin`` stream, ``communicate``, ``wait``, ``poll``, ``returncode`` and
``pid``.  This module intentionally implements that narrow surface instead of
trying to mirror every ``Popen`` option.

On Windows the child is created suspended, put in a newly-created private Job
Object, and resumed only after the assignment succeeds.  The extended startup
attribute list contains exactly the three child-side standard handles.  A
process is considered complete only after its process handle is signalled and
the Job reports zero active processes.  A failed Job query is therefore kept
as an unknown state; it is never converted into an empty tree.

The native API is kept behind ``_WindowsApi``.  Tests may inject a compatible
API object through ``api=`` without loading Win32 libraries.  This is also why
the module remains importable on non-Windows systems: constructing the native
launcher there raises a clear error rather than silently falling back to an
untracked process.
"""

from __future__ import annotations

from dataclasses import dataclass
import ctypes
from ctypes import wintypes
import io
import os
from pathlib import Path
import subprocess
import threading
import time
from typing import Any, Mapping, Sequence


_ULONG_PTR = ctypes.c_size_t


# Process creation and wait constants are stable Win32 ABI values.  Defining
# them unconditionally keeps imports and fake-API tests portable.
CREATE_SUSPENDED = 0x00000004
CREATE_UNICODE_ENVIRONMENT = 0x00000400
EXTENDED_STARTUPINFO_PRESENT = 0x00080000
CREATE_BREAKAWAY_FROM_JOB = 0x01000000
CREATE_NO_WINDOW = 0x08000000

STARTF_USESHOWWINDOW = 0x00000001
STARTF_USESTDHANDLES = 0x00000100
SW_HIDE = 0

PROC_THREAD_ATTRIBUTE_HANDLE_LIST = 0x00020002
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
JOB_OBJECT_BASIC_PROCESS_ID_LIST = 3
JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION = 1

WAIT_OBJECT_0 = 0x00000000
WAIT_TIMEOUT = 0x00000102
WAIT_FAILED = 0xFFFFFFFF
INFINITE = 0xFFFFFFFF
STILL_ACTIVE = 259

HANDLE_FLAG_INHERIT = 0x00000001
DUPLICATE_SAME_ACCESS = 0x00000002
ERROR_INSUFFICIENT_BUFFER = 122


class WindowsJobProcessError(RuntimeError):
    """A launch, wait, or Job membership operation failed.

    ``process`` is set to the wrapper itself when startup cleanup could not
    confirm that a worker ended.  The serial queue uses that retained object
    to block later work instead of releasing seriality unsafely.
    """

    def __init__(self, message: str, *, process: "WindowsJobProcess | None" = None) -> None:
        super().__init__(message)
        self.process = process


@dataclass(frozen=True)
class ProcessTreeSnapshot:
    """Safe snapshot of the root and its Job membership.

    ``active_processes`` and ``active_process_ids`` are unknown when the Job
    query failed.  ``tree_complete`` is true only after a successful zero
    count query following root termination.
    """

    root_pid: int
    root_running: bool | None
    root_returncode: int | None
    active_processes: int | None
    active_process_ids: tuple[int, ...]
    membership_confirmed: bool
    tree_complete: bool
    membership_error: str | None = None


# Friendly aliases for callers that prefer an explicit Windows name.
WindowsJobSnapshot = ProcessTreeSnapshot
JobProcessSnapshot = ProcessTreeSnapshot


def _as_int(value: object, name: str) -> int:
    """Convert a Win32 scalar while rejecting booleans and invalid values."""

    if isinstance(value, bool):
        raise TypeError(f"{name} deve ser inteiro, não bool")
    try:
        result = int(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise TypeError(f"{name} deve ser inteiro") from exc
    return result


def _bounded_error(value: object, limit: int = 512) -> str:
    text = str(value).replace("\x00", " ").strip()
    return (text or "erro sem mensagem")[:limit]


def _windows_error(prefix: str) -> OSError:
    code = ctypes.get_last_error()
    if code:
        error = ctypes.WinError(code)
        error.strerror = f"{prefix}: {error.strerror}"
        return error
    return OSError(prefix)


class _SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ("nLength", wintypes.DWORD),
        ("lpSecurityDescriptor", wintypes.LPVOID),
        ("bInheritHandle", wintypes.BOOL),
    ]


class _STARTUPINFOW(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("lpReserved", wintypes.LPWSTR),
        ("lpDesktop", wintypes.LPWSTR),
        ("lpTitle", wintypes.LPWSTR),
        ("dwX", wintypes.DWORD),
        ("dwY", wintypes.DWORD),
        ("dwXSize", wintypes.DWORD),
        ("dwYSize", wintypes.DWORD),
        ("dwXCountChars", wintypes.DWORD),
        ("dwYCountChars", wintypes.DWORD),
        ("dwFillAttribute", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("wShowWindow", wintypes.WORD),
        ("cbReserved2", wintypes.WORD),
        ("lpReserved2", wintypes.LPBYTE),
        ("hStdInput", wintypes.HANDLE),
        ("hStdOutput", wintypes.HANDLE),
        ("hStdError", wintypes.HANDLE),
    ]


class _STARTUPINFOEXW(ctypes.Structure):
    _fields_ = [
        ("StartupInfo", _STARTUPINFOW),
        ("lpAttributeList", wintypes.LPVOID),
    ]


class _PROCESS_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("hProcess", wintypes.HANDLE),
        ("hThread", wintypes.HANDLE),
        ("dwProcessId", wintypes.DWORD),
        ("dwThreadId", wintypes.DWORD),
    ]


class _IO_COUNTERS(ctypes.Structure):
    _fields_ = [
        ("ReadOperationCount", wintypes.ULARGE_INTEGER),
        ("WriteOperationCount", wintypes.ULARGE_INTEGER),
        ("OtherOperationCount", wintypes.ULARGE_INTEGER),
        ("ReadTransferCount", wintypes.ULARGE_INTEGER),
        ("WriteTransferCount", wintypes.ULARGE_INTEGER),
        ("OtherTransferCount", wintypes.ULARGE_INTEGER),
    ]


class _JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("PerProcessUserTimeLimit", wintypes.LARGE_INTEGER),
        ("PerJobUserTimeLimit", wintypes.LARGE_INTEGER),
        ("LimitFlags", wintypes.DWORD),
        ("MinimumWorkingSetSize", ctypes.c_size_t),
        ("MaximumWorkingSetSize", ctypes.c_size_t),
        ("ActiveProcessLimit", wintypes.DWORD),
        ("Affinity", _ULONG_PTR),
        ("PriorityClass", wintypes.DWORD),
        ("SchedulingClass", wintypes.DWORD),
    ]


class _JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("BasicLimitInformation", _JOBOBJECT_BASIC_LIMIT_INFORMATION),
        ("IoInfo", _IO_COUNTERS),
        ("ProcessMemoryLimit", ctypes.c_size_t),
        ("JobMemoryLimit", ctypes.c_size_t),
        ("PeakProcessMemoryUsed", ctypes.c_size_t),
        ("PeakJobMemoryUsed", ctypes.c_size_t),
    ]


class _JOBOBJECT_BASIC_ACCOUNTING_INFORMATION(ctypes.Structure):
    _fields_ = [
        ("TotalUserTime", wintypes.LARGE_INTEGER),
        ("TotalKernelTime", wintypes.LARGE_INTEGER),
        ("ThisPeriodTotalUserTime", wintypes.LARGE_INTEGER),
        ("ThisPeriodTotalKernelTime", wintypes.LARGE_INTEGER),
        ("TotalPageFaultCount", wintypes.DWORD),
        ("TotalProcesses", wintypes.DWORD),
        ("ActiveProcesses", wintypes.DWORD),
        ("TotalTerminatedProcesses", wintypes.DWORD),
    ]


class _JOBOBJECT_BASIC_PROCESS_ID_LIST_HEADER(ctypes.Structure):
    _fields_ = [
        ("NumberOfAssignedProcesses", wintypes.DWORD),
        ("NumberOfProcessIdsInList", wintypes.DWORD),
    ]


class _NativeStartup:
    """Own a STARTUPINFOEX and its attribute-list storage."""

    def __init__(self, api: "_WindowsApi", handles: Sequence[int], startupinfo: Any = None) -> None:
        if len(handles) != 3:
            raise ValueError("a lista de handles de stdio deve conter exatamente três itens")
        self._api = api
        self._closed = False
        self._attribute_list = wintypes.LPVOID()
        self._attribute_buffer: ctypes.Array[ctypes.c_char] | None = None
        self._handle_array = (wintypes.HANDLE * 3)(*(_as_int(item, "handle") for item in handles))
        self.info = _STARTUPINFOEXW()
        self.info.StartupInfo.cb = ctypes.sizeof(_STARTUPINFOEXW)
        self.info.StartupInfo.dwFlags = STARTF_USESTDHANDLES
        self.info.StartupInfo.hStdInput = self._handle_array[0]
        self.info.StartupInfo.hStdOutput = self._handle_array[1]
        self.info.StartupInfo.hStdError = self._handle_array[2]

        if startupinfo is not None:
            self.info.StartupInfo.dwFlags |= int(getattr(startupinfo, "dwFlags", 0) or 0) & STARTF_USESHOWWINDOW
            self.info.StartupInfo.wShowWindow = int(getattr(startupinfo, "wShowWindow", 0) or 0)

        size = ctypes.c_size_t(0)
        if api.InitializeProcThreadAttributeList(None, 1, 0, ctypes.byref(size)):
            raise _windows_error("InitializeProcThreadAttributeList inesperadamente aceitou lista nula")
        if size.value <= 0:
            raise _windows_error("InitializeProcThreadAttributeList não informou tamanho")
        self._attribute_buffer = ctypes.create_string_buffer(size.value)
        self._attribute_list = ctypes.cast(self._attribute_buffer, wintypes.LPVOID)
        if not api.InitializeProcThreadAttributeList(self._attribute_list, 1, 0, ctypes.byref(size)):
            raise _windows_error("não foi possível inicializar a lista de atributos de processo")
        self.info.lpAttributeList = self._attribute_list
        if not api.UpdateProcThreadAttribute(
            self._attribute_list,
            0,
            PROC_THREAD_ATTRIBUTE_HANDLE_LIST,
            ctypes.cast(self._handle_array, wintypes.LPVOID),
            ctypes.sizeof(self._handle_array),
            None,
            None,
        ):
            error = _windows_error("não foi possível registrar a lista explícita de handles")
            api.DeleteProcThreadAttributeList(self._attribute_list)
            self._closed = True
            raise error

    def pointer(self) -> ctypes.POINTER(_STARTUPINFOEXW):
        return ctypes.byref(self.info)

    def close(self) -> None:
        if self._closed:
            return
        if self._attribute_list:
            self._api.DeleteProcThreadAttributeList(self._attribute_list)
        self._closed = True
        self._attribute_list = wintypes.LPVOID()
        self._attribute_buffer = None


class _WindowsApi:
    """Thin, public Win32 calls used by :class:`WindowsJobProcess`."""

    def __init__(self) -> None:
        if os.name != "nt":
            raise WindowsJobProcessError("o launcher de Job Object exige Windows")
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._configure()

    def _configure(self) -> None:
        k = self.kernel32
        k.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        k.CreateJobObjectW.restype = wintypes.HANDLE
        k.SetInformationJobObject.argtypes = [wintypes.HANDLE, wintypes.INT, wintypes.LPVOID, wintypes.DWORD]
        k.SetInformationJobObject.restype = wintypes.BOOL
        k.CreatePipe.argtypes = [ctypes.POINTER(wintypes.HANDLE), ctypes.POINTER(wintypes.HANDLE), ctypes.POINTER(_SECURITY_ATTRIBUTES), wintypes.DWORD]
        k.CreatePipe.restype = wintypes.BOOL
        k.SetHandleInformation.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD]
        k.SetHandleInformation.restype = wintypes.BOOL
        k.DuplicateHandle.argtypes = [wintypes.HANDLE, wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.HANDLE), wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        k.DuplicateHandle.restype = wintypes.BOOL
        k.GetCurrentProcess.argtypes = []
        k.GetCurrentProcess.restype = wintypes.HANDLE
        k.CreateProcessW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.LPVOID, wintypes.LPVOID, wintypes.BOOL, wintypes.DWORD, wintypes.LPVOID, wintypes.LPCWSTR, ctypes.POINTER(_STARTUPINFOW), ctypes.POINTER(_PROCESS_INFORMATION)]
        k.CreateProcessW.restype = wintypes.BOOL
        k.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        k.AssignProcessToJobObject.restype = wintypes.BOOL
        k.ResumeThread.argtypes = [wintypes.HANDLE]
        k.ResumeThread.restype = wintypes.DWORD
        k.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.TerminateProcess.restype = wintypes.BOOL
        k.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        k.TerminateJobObject.restype = wintypes.BOOL
        k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        k.WaitForSingleObject.restype = wintypes.DWORD
        k.QueryInformationJobObject.argtypes = [wintypes.HANDLE, wintypes.INT, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD)]
        k.QueryInformationJobObject.restype = wintypes.BOOL
        k.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        k.GetExitCodeProcess.restype = wintypes.BOOL
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.CloseHandle.restype = wintypes.BOOL
        k.InitializeProcThreadAttributeList.argtypes = [wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.c_size_t)]
        k.InitializeProcThreadAttributeList.restype = wintypes.BOOL
        k.UpdateProcThreadAttribute.argtypes = [wintypes.LPVOID, wintypes.DWORD, ctypes.c_size_t, wintypes.LPVOID, ctypes.c_size_t, wintypes.LPVOID, ctypes.POINTER(ctypes.c_size_t)]
        k.UpdateProcThreadAttribute.restype = wintypes.BOOL
        k.DeleteProcThreadAttributeList.argtypes = [wintypes.LPVOID]
        k.DeleteProcThreadAttributeList.restype = None

    def _handle(self, value: object) -> wintypes.HANDLE:
        return wintypes.HANDLE(_as_int(value, "handle"))

    def create_job(self) -> int:
        handle = self.kernel32.CreateJobObjectW(None, None)
        if not handle:
            raise _windows_error("não foi possível criar o Job Object privado")
        value = int(handle)
        limits = _JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
        limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if not self.kernel32.SetInformationJobObject(
            self._handle(value),
            JOB_OBJECT_EXTENDED_LIMIT_INFORMATION,
            ctypes.byref(limits),
            ctypes.sizeof(limits),
        ):
            error = _windows_error("não foi possível configurar o Job Object privado")
            self.close_handle(value)
            raise error
        return value

    def create_pipe(self) -> tuple[int, int]:
        read_handle = wintypes.HANDLE()
        write_handle = wintypes.HANDLE()
        security = _SECURITY_ATTRIBUTES(
            ctypes.sizeof(_SECURITY_ATTRIBUTES),
            None,
            True,
        )
        if not self.kernel32.CreatePipe(
            ctypes.byref(read_handle),
            ctypes.byref(write_handle),
            ctypes.byref(security),
            0,
        ):
            raise _windows_error("não foi possível criar o pipe de stdin")
        return int(read_handle.value), int(write_handle.value)

    def duplicate_handle(self, handle: object, inherit: bool = True) -> int:
        target = wintypes.HANDLE()
        if not self.kernel32.DuplicateHandle(
            self.kernel32.GetCurrentProcess(),
            self._handle(handle),
            self.kernel32.GetCurrentProcess(),
            ctypes.byref(target),
            0,
            bool(inherit),
            DUPLICATE_SAME_ACCESS,
        ):
            raise _windows_error("não foi possível duplicar handle de stdio")
        return int(target.value)

    def open_pipe_writer(self, handle: object) -> io.BufferedWriter:
        import msvcrt

        fd = msvcrt.open_osfhandle(_as_int(handle, "handle"), os.O_WRONLY | os.O_BINARY)
        return os.fdopen(fd, "wb", buffering=0)

    def get_os_handle(self, stream: Any) -> int:
        import msvcrt

        try:
            value = msvcrt.get_osfhandle(stream.fileno())
        except (AttributeError, OSError, ValueError) as exc:
            raise TypeError("stdout/stderr deve ser um arquivo com fileno()") from exc
        if value == -1:
            raise OSError("stream não possui handle Windows válido")
        return int(value)

    def set_handle_inherit(self, handle: object, inherit: bool) -> None:
        flags = HANDLE_FLAG_INHERIT if inherit else 0
        if not self.kernel32.SetHandleInformation(self._handle(handle), HANDLE_FLAG_INHERIT, flags):
            raise _windows_error("não foi possível configurar herança de handle")

    def prepare_startup(self, handles: Sequence[int], startupinfo: Any = None) -> _NativeStartup:
        return _NativeStartup(self, handles, startupinfo)

    def _environment_block(self, env: Mapping[str, object] | None) -> ctypes.Array[wintypes.WCHAR] | None:
        if env is None:
            return None
        values: list[str] = []
        for key, value in env.items():
            if not isinstance(key, str) or "=" in key or "\x00" in key:
                raise ValueError("env contém nome de variável inválido")
            text = str(value)
            if "\x00" in text:
                raise ValueError("env contém valor de variável inválido")
            values.append(f"{key}={text}")
        encoded = "\x00".join(sorted(values)) + "\x00\x00"
        return ctypes.create_unicode_buffer(encoded)

    def create_process(
        self,
        command: Sequence[str],
        cwd: str | None,
        flags: int,
        startup: _NativeStartup,
        env: Mapping[str, object] | None = None,
    ) -> tuple[int, int, int]:
        if not command:
            raise ValueError("command não pode ser vazio")
        command_line = ctypes.create_unicode_buffer(subprocess.list2cmdline([str(item) for item in command]))
        env_block = self._environment_block(env)
        info = _PROCESS_INFORMATION()
        if not self.kernel32.CreateProcessW(
            None,
            command_line,
            None,
            None,
            True,
            _as_int(flags, "creationflags"),
            env_block,
            None if cwd is None else str(cwd),
            ctypes.cast(startup.pointer(), ctypes.POINTER(_STARTUPINFOW)),
            ctypes.byref(info),
        ):
            raise _windows_error("não foi possível criar o trabalhador suspenso")
        return int(info.dwProcessId), int(info.hProcess), int(info.hThread)

    def assign_process(self, job: object, process: object) -> bool:
        if not self.kernel32.AssignProcessToJobObject(self._handle(job), self._handle(process)):
            raise _windows_error("não foi possível associar o trabalhador ao Job Object")
        return True

    def resume_thread(self, thread: object) -> int:
        result = int(self.kernel32.ResumeThread(self._handle(thread)))
        if result == WAIT_FAILED:
            raise _windows_error("ResumeThread falhou")
        return result

    def terminate_process(self, process: object, exit_code: int) -> bool:
        return bool(self.kernel32.TerminateProcess(self._handle(process), _as_int(exit_code, "exit_code")))

    def terminate_job(self, job: object, exit_code: int) -> bool:
        return bool(self.kernel32.TerminateJobObject(self._handle(job), _as_int(exit_code, "exit_code")))

    def wait_handle(self, handle: object, timeout_ms: int) -> int:
        return int(self.kernel32.WaitForSingleObject(self._handle(handle), _as_int(timeout_ms, "timeout_ms")))

    def query_job_active(self, job: object) -> int:
        info = _JOBOBJECT_BASIC_ACCOUNTING_INFORMATION()
        returned = wintypes.DWORD()
        if not self.kernel32.QueryInformationJobObject(
            self._handle(job),
            JOB_OBJECT_BASIC_ACCOUNTING_INFORMATION,
            ctypes.byref(info),
            ctypes.sizeof(info),
            ctypes.byref(returned),
        ):
            raise _windows_error("não foi possível consultar processos ativos no Job")
        return int(info.ActiveProcesses)

    def query_job_process_ids(self, job: object) -> tuple[int, ...]:
        capacity = 32
        while True:
            size = ctypes.sizeof(_JOBOBJECT_BASIC_PROCESS_ID_LIST_HEADER) + ctypes.sizeof(_ULONG_PTR) * capacity
            buffer = ctypes.create_string_buffer(size)
            returned = wintypes.DWORD()
            if self.kernel32.QueryInformationJobObject(
                self._handle(job),
                JOB_OBJECT_BASIC_PROCESS_ID_LIST,
                ctypes.cast(buffer, wintypes.LPVOID),
                size,
                ctypes.byref(returned),
            ):
                header = _JOBOBJECT_BASIC_PROCESS_ID_LIST_HEADER.from_buffer(buffer)
                assigned = int(header.NumberOfAssignedProcesses)
                count = int(header.NumberOfProcessIdsInList)
                # The process list can grow between sizing and copying.  A
                # successful query may still report fewer IDs than assigned;
                # retry instead of silently truncating membership evidence.
                if assigned > count or count > capacity:
                    if assigned >= 65536 or count >= 65536:
                        raise _windows_error("lista de processos do Job excede o limite de consulta")
                    capacity = max(capacity * 2, assigned, count + 1)
                    continue
                offset = ctypes.sizeof(header)
                array_type = _ULONG_PTR * count
                values = array_type.from_buffer(buffer, offset) if count else ()
                return tuple(int(value) for value in values)
            if ctypes.get_last_error() != ERROR_INSUFFICIENT_BUFFER or capacity >= 65536:
                raise _windows_error("não foi possível consultar IDs de processos no Job")
            capacity *= 2

    def get_exit_code(self, process: object) -> int:
        value = wintypes.DWORD()
        if not self.kernel32.GetExitCodeProcess(self._handle(process), ctypes.byref(value)):
            raise _windows_error("não foi possível consultar o código de saída")
        return int(value.value)

    def close_handle(self, handle: object) -> None:
        if handle is None:
            return
        if not self.kernel32.CloseHandle(self._handle(handle)):
            raise _windows_error("não foi possível fechar handle")

    def InitializeProcThreadAttributeList(self, *args: Any) -> Any:
        return self.kernel32.InitializeProcThreadAttributeList(*args)

    def UpdateProcThreadAttribute(self, *args: Any) -> Any:
        return self.kernel32.UpdateProcThreadAttribute(*args)

    def DeleteProcThreadAttributeList(self, *args: Any) -> Any:
        return self.kernel32.DeleteProcThreadAttributeList(*args)


def _status_is(status: object, expected: int) -> bool:
    return type(status) is int and status == expected


class WindowsJobProcess:
    """Popen-compatible worker bound to a private Windows Job Object."""

    _SUPPORTED_CREATION_FLAGS = CREATE_NO_WINDOW | CREATE_UNICODE_ENVIRONMENT

    def __init__(
        self,
        args: Sequence[str],
        *,
        cwd: str | Path | None = None,
        stdin: Any = None,
        stdout: Any = None,
        stderr: Any = None,
        shell: bool = False,
        text: bool | None = None,
        universal_newlines: bool | None = None,
        encoding: str | None = None,
        errors: str | None = None,
        creationflags: int = 0,
        startupinfo: Any = None,
        env: Mapping[str, object] | None = None,
        close_fds: bool = True,
        api: Any = None,
    ) -> None:
        self.args = tuple(args)
        self.pid = 0
        self.stdin: Any = None
        self.stdout = None
        self.stderr = None
        self._lock = threading.RLock()
        self._api = api
        self._job_handle: Any = None
        self._process_handle: Any = None
        self._thread_handle: Any = None
        self._startup: Any = None
        self._child_stdin_handle: Any = None
        self._parent_stdin_handle: Any = None
        self._owned_stdio_handles: list[Any] = []
        self._root_signaled = False
        self._root_returncode: int | None = None
        self._tree_complete = False
        self._cached_ids: tuple[int, ...] = ()
        self._cached_active: int | None = None
        self._membership_confirmed = False
        self._membership_error: str | None = None
        self._closed = False
        self._close_error: BaseException | None = None
        self._startup_cleanup_unconfirmed = False

        self._validate_options(
            args,
            cwd=cwd,
            stdin=stdin,
            stdout=stdout,
            stderr=stderr,
            shell=shell,
            text=text,
            universal_newlines=universal_newlines,
            encoding=encoding,
            errors=errors,
            creationflags=creationflags,
            startupinfo=startupinfo,
            env=env,
            close_fds=close_fds,
        )
        command = tuple(str(item) for item in args)
        self.args = command
        if self._api is None:
            self._api = _WindowsApi()
        self._launch(command, cwd, stdin, stdout, stderr, creationflags, startupinfo, env)

    @staticmethod
    def _validate_options(
        args: Sequence[str],
        *,
        cwd: str | Path | None,
        stdin: Any,
        stdout: Any,
        stderr: Any,
        shell: bool,
        text: bool | None,
        universal_newlines: bool | None,
        encoding: str | None,
        errors: str | None,
        creationflags: int,
        startupinfo: Any,
        env: Mapping[str, object] | None,
        close_fds: bool,
    ) -> None:
        if isinstance(args, (str, bytes)) or not args or any(not isinstance(item, str) or not item for item in args):
            raise TypeError("args deve ser uma sequência não vazia de strings")
        if shell:
            raise ValueError("shell=True não é suportado pelo launcher de Job Object")
        if text or universal_newlines:
            raise ValueError("text/universal_newlines não são suportados; use bytes")
        if encoding is not None or errors is not None:
            raise ValueError("encoding/errors não são suportados; use bytes")
        if not close_fds:
            raise ValueError("close_fds=False não é suportado")
        if stdin is not subprocess.PIPE:
            raise ValueError("stdin deve ser subprocess.PIPE")
        for name, stream in (("stdout", stdout), ("stderr", stderr)):
            if stream is None or stream in (subprocess.PIPE, subprocess.DEVNULL):
                raise ValueError(f"{name} deve ser um arquivo aberto; pipes e DEVNULL não são suportados")
            if not callable(getattr(stream, "fileno", None)):
                raise TypeError(f"{name} deve ser um arquivo com fileno()")
        if isinstance(creationflags, bool) or not isinstance(creationflags, int) or creationflags < 0:
            raise ValueError("creationflags inválido")
        if creationflags & CREATE_BREAKAWAY_FROM_JOB:
            raise ValueError("CREATE_BREAKAWAY_FROM_JOB não é permitido")
        unsupported = creationflags & ~WindowsJobProcess._SUPPORTED_CREATION_FLAGS
        if unsupported:
            raise ValueError(f"creationflags não suportadas: 0x{unsupported:x}")
        if startupinfo is not None and int(getattr(startupinfo, "dwFlags", 0) or 0) & STARTF_USESTDHANDLES:
            raise ValueError("startupinfo não pode fornecer handles de stdio")
        if env is not None and not isinstance(env, Mapping):
            raise TypeError("env deve ser um mapeamento")
        if cwd is not None and not isinstance(cwd, (str, Path)):
            raise TypeError("cwd deve ser caminho ou None")

    def _launch(
        self,
        command: Sequence[str],
        cwd: str | Path | None,
        stdin: Any,
        stdout: Any,
        stderr: Any,
        creationflags: int,
        startupinfo: Any,
        env: Mapping[str, object] | None,
    ) -> None:
        api = self._api
        process_created = False
        try:
            self._job_handle = api.create_job()
            self._child_stdin_handle, parent_stdin_handle = api.create_pipe()
            self._parent_stdin_handle = parent_stdin_handle
            api.set_handle_inherit(self._child_stdin_handle, True)
            api.set_handle_inherit(parent_stdin_handle, False)
            self.stdin = api.open_pipe_writer(parent_stdin_handle)
            # ``open_pipe_writer`` transfers ownership of this OS handle to
            # the returned file object (open_osfhandle semantics).  Closing
            # it here would leave ``stdin`` backed by an invalid descriptor.
            self._parent_stdin_handle = None
            parent_stdin_handle = None

            output_handles: list[Any] = []
            for stream in (stdout, stderr):
                source = api.get_os_handle(stream)
                duplicate = api.duplicate_handle(source, inherit=True)
                output_handles.append(duplicate)
                self._owned_stdio_handles.append(duplicate)
                # Register ownership before any operation that can fail so a
                # SetHandleInformation error cannot leak the duplicate.
                api.set_handle_inherit(duplicate, True)

            stdio_handles = (self._child_stdin_handle, output_handles[0], output_handles[1])
            self._startup = api.prepare_startup(stdio_handles, startupinfo=startupinfo)
            flags = _as_int(creationflags, "creationflags") | CREATE_SUSPENDED | EXTENDED_STARTUPINFO_PRESENT
            if env is not None:
                flags |= CREATE_UNICODE_ENVIRONMENT
            created = api.create_process(
                command,
                None if cwd is None else str(cwd),
                flags,
                self._startup,
                env=env,
            )
            try:
                self.pid, self._process_handle, self._thread_handle = created
            except (TypeError, ValueError) as exc:
                raise WindowsJobProcessError("API de criação retornou informações inválidas") from exc
            self.pid = _as_int(self.pid, "pid")
            process_created = True

            if not bool(api.assign_process(self._job_handle, self._process_handle)):
                raise WindowsJobProcessError("não foi possível associar o trabalhador ao Job Object")
            resume_result = api.resume_thread(self._thread_handle)
            if type(resume_result) is not int or resume_result != 1:
                if resume_result == WAIT_FAILED:
                    raise WindowsJobProcessError("ResumeThread falhou")
                raise WindowsJobProcessError("ResumeThread retornou contador inesperado")

            self._close_startup_handles(close_process=False)
        except BaseException as exc:  # noqa: BLE001
            if process_created:
                confirmed = self._cleanup_failed_startup()
                raise WindowsJobProcessError(
                    _bounded_error(exc),
                    process=None if confirmed else self,
                ) from exc
            self._cleanup_unstarted()
            if isinstance(exc, WindowsJobProcessError):
                raise exc
            raise WindowsJobProcessError(_bounded_error(exc)) from exc

    def _close_startup_handles(self, *, close_process: bool) -> bool:
        errors: list[BaseException] = []
        if self._startup is not None:
            try:
                self._startup.close()
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)
            else:
                self._startup = None
        if self._thread_handle is not None:
            try:
                self._api.close_handle(self._thread_handle)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)
            else:
                self._thread_handle = None
        if self._child_stdin_handle is not None:
            try:
                self._api.close_handle(self._child_stdin_handle)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)
            else:
                self._child_stdin_handle = None
        remaining_stdio: list[Any] = []
        for handle in self._owned_stdio_handles:
            try:
                self._api.close_handle(handle)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)
                remaining_stdio.append(handle)
        self._owned_stdio_handles = remaining_stdio
        if close_process and self._process_handle is not None:
            try:
                self._api.close_handle(self._process_handle)
            except BaseException as exc:  # noqa: BLE001
                errors.append(exc)
            else:
                self._process_handle = None
        if errors and self._close_error is None:
            self._close_error = errors[0]
        return not errors

    def _close_stdin(self) -> bool:
        with self._lock:
            stream = self.stdin
            if stream is None:
                return True
            try:
                stream.close()
            except ValueError:
                # A stream already closed by its owner is no longer retained.
                self.stdin = None
                return True
            except OSError as exc:
                if self._close_error is None:
                    self._close_error = exc
                return False
            self.stdin = None
            return True

    def _cleanup_unstarted(self) -> None:
        self._close_startup_handles(close_process=False)
        self._close_stdin()
        if self._parent_stdin_handle is not None:
            try:
                self._api.close_handle(self._parent_stdin_handle)
            except BaseException as exc:
                if self._close_error is None:
                    self._close_error = exc
            else:
                self._parent_stdin_handle = None
        if self._job_handle is not None:
            try:
                self._api.close_handle(self._job_handle)
            except BaseException as exc:
                if self._close_error is None:
                    self._close_error = exc
            else:
                self._job_handle = None

    def _cleanup_failed_startup(self) -> bool:
        """Terminate the new root and report whether its end was confirmed."""

        terminate_ok = False
        wait_ok = False
        if self._process_handle is not None:
            try:
                terminate_ok = bool(self._api.terminate_process(self._process_handle, 0xC000013A))
            except BaseException:
                terminate_ok = False
            if terminate_ok:
                try:
                    # Startup cleanup must be bounded.  A failed termination
                    # cannot be allowed to strand the coordinator in an
                    # infinite wait; the retained wrapper will block E015.
                    wait_ok = _status_is(
                        self._api.wait_handle(self._process_handle, 1000),
                        WAIT_OBJECT_0,
                    )
                except BaseException:
                    wait_ok = False

        handles_closed = self._close_startup_handles(close_process=terminate_ok and wait_ok)
        stdin_closed = self._close_stdin()
        if terminate_ok and wait_ok and handles_closed and stdin_closed:
            if self._job_handle is not None:
                try:
                    self._api.close_handle(self._job_handle)
                except BaseException as exc:
                    if self._close_error is None:
                        self._close_error = exc
                    self._startup_cleanup_unconfirmed = True
                    return False
                else:
                    self._job_handle = None
            self._closed = True
            self._startup_cleanup_unconfirmed = False
            return True
        self._startup_cleanup_unconfirmed = True
        return False

    @property
    def startup_cleanup_unconfirmed(self) -> bool:
        """Whether constructor cleanup could not confirm the worker ended."""

        with self._lock:
            return self._startup_cleanup_unconfirmed

    @property
    def cleanup_confirmed(self) -> bool:
        """Whether all parent-owned launch and lifecycle handles were closed."""

        with self._lock:
            return self._closed and self._close_error is None

    @property
    def cleanup_error(self) -> str | None:
        """Bounded diagnostic for an owned handle that could not be closed."""

        with self._lock:
            return None if self._close_error is None else _bounded_error(self._close_error)

    def _root_wait_locked(self, timeout_ms: int) -> bool:
        if self._root_signaled:
            return True
        if self._process_handle is None:
            return False
        status = self._api.wait_handle(self._process_handle, timeout_ms)
        if _status_is(status, WAIT_OBJECT_0):
            # Cache a signalled root only after the exit-code query succeeds;
            # an unknown exit code must remain recoverable on the next poll.
            code = _as_int(self._api.get_exit_code(self._process_handle), "exit_code")
            self._root_returncode = code
            self._root_signaled = True
            return True
        if _status_is(status, WAIT_TIMEOUT):
            return False
        raise WindowsJobProcessError(f"WaitForSingleObject do trabalhador falhou: 0x{int(status):x}", process=self)

    def _root_wait(self, timeout_ms: int) -> bool:
        with self._lock:
            return self._root_wait_locked(timeout_ms)

    def _query_membership_locked(self) -> tuple[int, tuple[int, ...]]:
        if self._job_handle is None:
            if self._tree_complete:
                return 0, ()
            raise WindowsJobProcessError("Job Object não está disponível", process=self)
        active = _as_int(self._api.query_job_active(self._job_handle), "active_processes")
        if active < 0:
            raise WindowsJobProcessError("Job Object retornou contagem inválida", process=self)
        ids_value = self._api.query_job_process_ids(self._job_handle)
        if ids_value is None:
            raise WindowsJobProcessError("Job Object não retornou IDs de processos", process=self)
        ids = tuple(_as_int(value, "process_id") for value in ids_value)
        if any(value <= 0 for value in ids):
            raise WindowsJobProcessError("Job Object retornou ID de processo inválido", process=self)
        self._cached_active = active
        self._cached_ids = ids
        self._membership_confirmed = True
        self._membership_error = None
        return active, ids

    def _query_membership(self) -> tuple[int, tuple[int, ...]]:
        with self._lock:
            return self._query_membership_locked()

    def _mark_membership_error(self, exc: BaseException) -> None:
        with self._lock:
            self._membership_confirmed = False
            self._membership_error = _bounded_error(exc)
            self._cached_active = None
            self._cached_ids = ()

    def _complete_tree_locked(self, active: int, ids: tuple[int, ...]) -> int:
        if active != 0:
            raise WindowsJobProcessError("tentativa de concluir árvore com processos ativos", process=self)
        with self._lock:
            self._tree_complete = True
            self._cached_active = 0
            self._cached_ids = ()
            self._membership_confirmed = True
            code = self._root_returncode
        stdin_closed = self._close_stdin()
        handles_closed = self._close_startup_handles(close_process=True)
        job_closed = True
        if self._job_handle is not None:
            try:
                self._api.close_handle(self._job_handle)
            except BaseException as exc:  # noqa: BLE001
                self._close_error = exc
                job_closed = False
            else:
                self._job_handle = None
        self._closed = stdin_closed and handles_closed and job_closed
        if code is None:
            raise WindowsJobProcessError("árvore concluída sem código de saída", process=self)
        if not self._closed:
            detail = _bounded_error(self._close_error or "handle não liberado")
            # The tree itself is known to be gone, but an owned handle was not
            # released.  Surface that fact on the first wait so the queue
            # records a failed execution; a subsequent reap can still return
            # this already-confirmed exit code without starting another worker.
            raise WindowsJobProcessError(
                f"árvore concluída, mas a limpeza de handles falhou: {detail}",
                process=self,
            )
        return code

    def _complete_tree(self, active: int, ids: tuple[int, ...]) -> int:
        with self._lock:
            return self._complete_tree_locked(active, ids)

    def wait(self, timeout: float | None = None) -> int:
        """Wait for root exit and then for zero active Job processes."""

        if timeout is not None and timeout < 0:
            raise ValueError("timeout deve ser não negativo")
        with self._lock:
            if self._tree_complete and self._root_returncode is not None:
                return self._root_returncode
        deadline = None if timeout is None else time.monotonic() + timeout

        def remaining_ms() -> int:
            if deadline is None:
                return INFINITE
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(self.args, timeout)
            return max(0, int(remaining * 1000))

        # Use bounded root checks as well as bounded Job checks.  An infinite
        # wait while holding the process lock would starve concurrent poll()
        # and snapshot() calls until the worker exits.
        while True:
            with self._lock:
                if self._root_wait_locked(min(50, remaining_ms())):
                    break
            time.sleep(0.001)
        while True:
            with self._lock:
                try:
                    active, ids = self._query_membership_locked()
                except BaseException as exc:  # noqa: BLE001
                    self._mark_membership_error(exc)
                    if isinstance(exc, WindowsJobProcessError) and exc.process is self:
                        raise
                    raise WindowsJobProcessError(_bounded_error(exc), process=self) from exc
                if active == 0:
                    return self._complete_tree_locked(active, ids)
            # The Job handle is not a reliable natural-completion signal on
            # every supported Windows configuration.  Sleep outside the
            # process lock and consult the Job again; only its zero active
            # count proves the tree is gone.  This also lets concurrent
            # snapshot()/poll() calls observe the live tree promptly.
            delay = 0.05
            if deadline is not None:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(self.args, timeout)
                delay = min(delay, remaining)
            time.sleep(delay)

    def poll(self) -> int | None:
        """Return root exit code only after the complete Job tree is gone."""

        with self._lock:
            if self._tree_complete:
                return self._root_returncode
            try:
                if not self._root_wait_locked(0):
                    return None
                active, ids = self._query_membership_locked()
                if active == 0:
                    return self._complete_tree_locked(active, ids)
                return None
            except BaseException as exc:  # noqa: BLE001
                self._mark_membership_error(exc)
                return None

    @property
    def returncode(self) -> int | None:
        with self._lock:
            return self._root_returncode if self._tree_complete else None

    def communicate(self, input: bytes | bytearray | None = None, timeout: float | None = None) -> int:
        """Write one binary request, close stdin, and wait for the full tree."""

        if input is not None and not isinstance(input, (bytes, bytearray)):
            raise TypeError("input deve ser bytes")
        stream = self.stdin
        if input is not None and stream is not None:
            try:
                stream.write(bytes(input))
                stream.flush()
            except (BrokenPipeError, OSError, ValueError):
                # Popen.communicate treats a closed child stdin as a normal
                # end-of-input condition; the process result remains the
                # authority.
                pass
        self._close_stdin()
        return self.wait(timeout=timeout)

    def terminate_tree(self, exit_code: int = 0xC000013A) -> None:
        """Terminate only this process' private Job tree."""
        with self._lock:
            job = self._job_handle
        if job is None:
            raise WindowsJobProcessError("Job Object não está disponível", process=self)
        if not bool(self._api.terminate_job(job, exit_code)):
            raise WindowsJobProcessError("não foi possível encerrar o Job Object", process=self)

    def snapshot(self) -> ProcessTreeSnapshot:
        """Return a membership-aware snapshot without guessing on failures."""

        with self._lock:
            if self._tree_complete:
                return ProcessTreeSnapshot(
                    root_pid=self.pid,
                    root_running=False,
                    root_returncode=self._root_returncode,
                    active_processes=0,
                    active_process_ids=(),
                    membership_confirmed=True,
                    tree_complete=True,
                    membership_error=None,
                )
            root_running: bool | None = None
            try:
                root_running = not self._root_wait_locked(0)
                active, ids = self._query_membership_locked()
            except BaseException as exc:  # noqa: BLE001
                self._mark_membership_error(exc)
                return ProcessTreeSnapshot(
                    root_pid=self.pid,
                    root_running=root_running,
                    root_returncode=self._root_returncode,
                    active_processes=None,
                    active_process_ids=(),
                    membership_confirmed=False,
                    tree_complete=False,
                    membership_error=_bounded_error(exc),
                )
            if not root_running and active == 0:
                self._complete_tree_locked(active, ids)
                return ProcessTreeSnapshot(
                    root_pid=self.pid,
                    root_running=False,
                    root_returncode=self._root_returncode,
                    active_processes=0,
                    active_process_ids=(),
                    membership_confirmed=True,
                    tree_complete=True,
                    membership_error=None,
                )
            return ProcessTreeSnapshot(
                root_pid=self.pid,
                root_running=root_running,
                root_returncode=self._root_returncode,
                active_processes=active,
                active_process_ids=ids,
                membership_confirmed=True,
                tree_complete=False,
                membership_error=None,
            )


__all__ = [
    "CREATE_BREAKAWAY_FROM_JOB",
    "CREATE_NO_WINDOW",
    "CREATE_SUSPENDED",
    "EXTENDED_STARTUPINFO_PRESENT",
    "INFINITE",
    "JobProcessSnapshot",
    "ProcessTreeSnapshot",
    "WAIT_FAILED",
    "WAIT_OBJECT_0",
    "WAIT_TIMEOUT",
    "WindowsJobProcess",
    "WindowsJobProcessError",
    "WindowsJobSnapshot",
]
