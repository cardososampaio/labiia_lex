"""Shared classification of anomalous R process termination on Windows.

R 4.6.0 on Windows can terminate with an anomalous exit code *after* the
script has produced its output. The reported codes are process-level
finalisation faults (access violation, heap corruption, stack overrun), not
R-level errors: the artifacts on disk are complete and valid.

The policy below is deliberately narrow:

* exit code ``0`` is always normal success;
* a *known* anomalous code is accepted only when the caller proves the
  expected artifact is valid **or** a strong success sentinel is present in
  stdout; every acceptance is logged as an explicit warning;
* a real R error on stderr always rejects, even with a valid artifact;
* unknown codes always reject;
* absence of artifact and sentinel always rejects.

The list of codes is intentionally small and documented. It is never keyed on
package names: the same finalisation fault may come from any compiled package.
"""

from __future__ import annotations

from typing import Callable, Iterable, Optional, Tuple

#: Windows process exit codes observed for abnormal finalisation of R 4.6.0.
#: 0xC0000005 (access violation) is the one reported by the product's users;
#: the others are the same family of process-level teardown faults.
ANOMALOUS_EXIT_CODES: Tuple[int, ...] = (
    3221225477,  # 0xC0000005 STATUS_ACCESS_VIOLATION
    3221226356,  # 0xC0000374 STATUS_HEAP_CORRUPTION
    3221226505,  # 0xC0000409 STATUS_STACK_BUFFER_OVERRUN
    3221225786,  # 0xC000013A STATUS_CONTROL_C_EXIT (killed by Ctrl+C)
    1073741510,  # 0x40000006, same event reported as unsigned 32-bit value
)

#: stderr fragments that prove the R interpreter itself reported an error.
#: Locale/encoding warnings are intentionally absent: they are noise.
REAL_R_ERROR_MARKERS: Tuple[str, ...] = (
    "error in ",
    "error:",
    "execution halted",
    "could not find function",
    "unable to load shared object",
    "there is no package called",
    "unexpected symbol",
    "unexpected end of input",
    "cannot open file",
    "cannot open the connection",
    "failed to load",
    "object not found",
)

#: stderr fragments that must never be treated as real errors.
LOCALE_NOISE_MARKERS: Tuple[str, ...] = (
    "cannot find locale",
    "unable to set locale",
    "locale category",
    "utf-8",
    "latin-1",
    "catalog not found",
    "input string is invalid in this locale",
)


def is_anomalous_exit_code(return_code: int) -> bool:
    """Return True for a known Windows finalisation fault code."""
    try:
        value = int(return_code)
    except (TypeError, ValueError):
        return False
    if value < 0:
        # On POSIX, shells report negative signal numbers; not our target.
        value = value & 0xFFFFFFFF
    return value in ANOMALOUS_EXIT_CODES


def stderr_has_real_r_error(stderr: str) -> bool:
    """Return True when stderr carries a real R error (locale noise excluded)."""
    if not stderr:
        return False
    text = str(stderr).strip()
    if not text:
        return False
    lowered = text.lower()
    for marker in REAL_R_ERROR_MARKERS:
        if marker in lowered:
            # Locale noise can embed the marker inside an unrelated warning;
            # check the noise list first for the specific line.
            for line in lowered.splitlines():
                if marker in line and not any(
                    noise in line for noise in LOCALE_NOISE_MARKERS
                ):
                    return True
    return False


def last_nonempty_line(stdout: str) -> str:
    """Return the last non-empty stdout line (used for sentinel checks)."""
    if not stdout:
        return ""
    for line in reversed(str(stdout).splitlines()):
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def stdout_has_sentinel(stdout: str, sentinel: str) -> bool:
    """Return True when ``sentinel`` appears as a standalone stdout line."""
    if not sentinel:
        return False
    wanted = str(sentinel).strip()
    if not wanted:
        return False
    lowered = wanted.lower()
    for line in str(stdout or "").splitlines():
        if line.strip().lower() == lowered:
            return True
    return False


def classify_r_exit(
    *,
    return_code: int,
    stdout: str,
    stderr: str,
    expected_artifact: Optional[Callable[[], bool]] = None,
    success_sentinel: Optional[str] = None,
    accept_anomalous_exit: bool = True,
    script_path: str = "",
) -> Tuple[bool, str]:
    """Decide whether an R process result is acceptable.

    Returns a tuple ``(accepted, reason)``. When ``accepted`` is True and the
    exit code was abnormal, ``reason`` is a human-readable justification that
    callers must log as a warning. An empty reason means a normal success or a
    rejected result (callers raise their own error for the latter).
    """
    if int(return_code) == 0:
        return True, ""

    reasons: list[str] = []
    anomalous = is_anomalous_exit_code(return_code)
    artifact_ok = False
    if expected_artifact is not None:
        try:
            artifact_ok = bool(expected_artifact())
        except Exception as exc:  # noqa: BLE001 - artifact probe must not mask errors
            artifact_ok = False
            reasons.append(f"falha ao verificar artefato: {exc}")
    sentinel_ok = stdout_has_sentinel(stdout, success_sentinel or "")

    if not anomalous:
        return False, ""

    if stderr_has_real_r_error(stderr):
        return False, ""

    if not artifact_ok and not sentinel_ok:
        return False, ""

    evidence: list[str]
    if artifact_ok and sentinel_ok:
        evidence = ["artefato valido", f"sentinela '{success_sentinel}' presente"]
    elif artifact_ok:
        evidence = ["artefato valido"]
    else:
        evidence = [f"sentinela '{success_sentinel}' presente"]

    reason = (
        f"R finalizou com codigo anomalo {int(return_code)} (0x{int(return_code) & 0xFFFFFFFF:08X}) "
        f"apos produzir resultado; aceito com base em {', '.join(evidence)}"
    )
    if reasons:
        reason += f" ({'; '.join(reasons)})"
    if script_path:
        reason += f"; script={script_path}"
    if not accept_anomalous_exit:
        return False, ""
    return True, reason


__all__ = [
    "ANOMALOUS_EXIT_CODES",
    "REAL_R_ERROR_MARKERS",
    "LOCALE_NOISE_MARKERS",
    "is_anomalous_exit_code",
    "stderr_has_real_r_error",
    "stdout_has_sentinel",
    "last_nonempty_line",
    "classify_r_exit",
]
