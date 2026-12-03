"""The ordered registry of gate checks. Each gate lives in its own module."""

from . import (
    approval,
    container_build,
    dependency_audit,
    lint,
    sast,
    sbom,
    secret_scan,
    signature,
    unit_tests,
)

CHECKS = {
    module.GATE_ID: module
    for module in (
        lint, unit_tests, sast, dependency_audit, secret_scan, container_build, sbom, signature, approval,
    )
}
