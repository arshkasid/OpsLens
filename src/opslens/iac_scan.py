"""Tiny, dependency-free IaC risk checks. Heuristic only; not a replacement for tfsec/checkov."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Finding:
    rule: str
    severity: str
    file: str
    line: int
    message: str


_RULES = [
    ("open-ingress", "high", re.compile(r'cidr_blocks\s*=\s*\[.*"0\.0\.0\.0/0".*\]'),
     "Ingress open to the whole internet."),
    ("public-bucket", "high", re.compile(r'acl\s*=\s*"public-read(-write)?"'),
     "Storage bucket ACL is public."),
    ("plaintext-secret", "high", re.compile(r'(password|secret|api_key)\s*=\s*"[^"$]{4,}"', re.IGNORECASE),
     "Hardcoded secret value; use a secret store or variable."),
    ("unencrypted-storage", "medium", re.compile(r'encrypted\s*=\s*false'),
     "Encryption is explicitly disabled."),
    ("http-only", "medium", re.compile(r'(https_only|enforce_https)\s*=\s*false', re.IGNORECASE),
     "HTTPS is not enforced."),
    # Bicep uses `key: value` (colon) and single-quoted strings.
    ("http-only", "medium",
     re.compile(r"(httpsOnly|supportsHttpsTrafficOnly)\s*:\s*false", re.IGNORECASE),
     "HTTPS is not enforced."),
    ("weak-tls", "medium",
     re.compile(r"(minimumTlsVersion|minTlsVersion|minimalTlsVersion)\s*[:=]\s*['\"]?(TLS1_[01]|1\.[01])\b",
                re.IGNORECASE),
     "Minimum TLS version is below 1.2."),
    ("public-bucket", "high", re.compile(r"allowBlobPublicAccess\s*[:=]\s*true", re.IGNORECASE),
     "Blob public access is allowed."),
    ("public-bucket", "high",
     re.compile(r"(publicAccess|allow_nested_items_to_be_public)\s*[:=]\s*['\"]?(Blob|Container|true)\b",
                re.IGNORECASE),
     "Container or blob data is publicly readable."),
    ("unencrypted-storage", "medium",
     re.compile(r"(requireInfrastructureEncryption|encryptionEnabled|encrypted)\s*:\s*false",
                re.IGNORECASE),
     "Encryption is explicitly disabled."),
]


def scan_text(file: str, content: str) -> list[Finding]:
    findings: list[Finding] = []
    for lineno, line in enumerate(content.splitlines(), start=1):
        for rule, severity, pattern, message in _RULES:
            if pattern.search(line):
                findings.append(Finding(rule, severity, file, lineno, message))
    return findings


def scan_dir(root: Path, subpath: str = "") -> list[Finding]:
    base = (root / subpath).resolve()
    if root.resolve() not in [base, *base.parents]:
        raise ValueError("path escapes the corpus root")
    files = [base] if base.is_file() else sorted(base.rglob("*"))
    out: list[Finding] = []
    for p in files:
        if p.is_file() and p.suffix in {".tf", ".bicep"}:
            out.extend(scan_text(p.relative_to(root.resolve()).as_posix(),
                                 p.read_text(encoding="utf-8", errors="replace")))
    return out
