"""Extensible read-only adapter contract for Vector World archived research tools.

Adding a new offline tool requires only implementing a ToolAdapter subclass and
registering it in adapters/__init__.py — no changes to the core capture, IR,
validator, publisher, or orchestrator pipeline.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter_ns, process_time_ns
from typing import Any

from ..ir_validator import LoadedBuffers


def canonical_json_bytes(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def detect_node_binary() -> tuple[str, str]:
    """Prefer Node 24 if installed; otherwise fall back to active `node` and report actual version."""
    candidates: list[str] = []
    env_override = os.environ.get("VW_NODE_BIN")
    if env_override:
        candidates.append(env_override)
    for name in ("node24",):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    nvm_root = Path("/opt/nvm/versions/node")
    if nvm_root.is_dir():
        for entry in sorted(nvm_root.glob("v24.*"), reverse=True):
            b = entry / "bin" / "node"
            if b.is_file():
                candidates.append(str(b))
    default_node = shutil.which("node")
    if default_node:
        candidates.append(default_node)

    for cand in candidates:
        try:
            out = subprocess.check_output([cand, "-v"], text=True, stderr=subprocess.STDOUT, timeout=10).strip()
            if out.startswith("v"):
                return cand, out
        except Exception:
            continue
    raise RuntimeError("No working Node.js binary found on PATH")


def run_subprocess_timed(
    cmd: list[str],
    *,
    cwd: Path,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Run an external tool command without shell interpolation, measuring wall time and output digest."""
    w0 = perf_counter_ns()
    proc = subprocess.run(cmd, cwd=cwd, capture_output=True, timeout=timeout)
    wall_ms = (perf_counter_ns() - w0) / 1e6
    stdout = proc.stdout
    stderr_text = proc.stderr.decode("utf-8", errors="replace").strip()
    return {
        "command": cmd,
        "returncode": proc.returncode,
        "wall_ms": round(wall_ms, 3),
        "stdout_bytes": len(stdout),
        "stdout_sha256": sha256_bytes(stdout),
        "stderr": stderr_text,
        "stdout": stdout,
    }


def timed_call(fn):
    c0, w0 = process_time_ns(), perf_counter_ns()
    val = fn()
    return val, round((process_time_ns() - c0) / 1e6, 3), round((perf_counter_ns() - w0) / 1e6, 3)


@dataclass(frozen=True)
class AdapterContext:
    repo_root: Path
    node_bin: str
    node_version: str
    python_bin: str
    work_dir: Path
    run_original_cli: bool = True


@dataclass
class AdapterResult:
    tool_name: str
    tool_path: str
    stage_kind: str
    status: str  # PASS | PARTIAL_COMPATIBLE | WAIT_INPUT | FAIL | UNKNOWN
    target_compatibility: str  # EXACT_SAME_SOURCE | SAME_BUILDING_PINNED_CAMERA | PARTIAL_FIXED_SNAPSHOT | INCOMPATIBLE_FIXED_SNAPSHOT
    member_coverage: dict[str, Any]
    original_cli: dict[str, Any]
    adapter_run: dict[str, Any]
    domain_limitations: list[str]
    may_write_authoritative: bool = False
    runtime_evidence: dict[str, Any] = field(default_factory=lambda: {
        "offline_tool_usable": False,
        "engine_integrated": False,
        "gpu_verified": False,
        "player_tested": False,
        "gpu_status": "WAIT_INPUT",
        "gameplay_status": "WAIT_INPUT",
    })
    failure_reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool_name": self.tool_name,
            "tool_path": self.tool_path,
            "stage_kind": self.stage_kind,
            "status": self.status,
            "target_compatibility": self.target_compatibility,
            "may_write_authoritative": self.may_write_authoritative,
            "member_coverage": self.member_coverage,
            "original_cli": self.original_cli,
            "adapter_run": self.adapter_run,
            "domain_limitations": self.domain_limitations,
            "runtime_evidence": self.runtime_evidence,
            "failure_reasons": self.failure_reasons,
        }


class ToolAdapter(ABC):
    """Read-only adapter contract for integrating an archived research tool."""

    tool_name: str
    tool_path: str
    stage_kind: str = "OFFLINE_PREP_ANALYSIS"
    may_write_authoritative: bool = False

    @abstractmethod
    def run(
        self,
        record: dict[str, Any],
        buffers: LoadedBuffers,
        context: AdapterContext,
    ) -> AdapterResult:
        """Execute original tool (preserving all checks) + unified-record adapter."""
