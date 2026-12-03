"""Loads the versioned policy. The file is the single source of gate order, profiles and thresholds."""

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class GateSpec:
    id: str
    title: str
    stage: str


@dataclass(frozen=True)
class Policy:
    version: str
    signer_workflow: str
    gates: dict[str, GateSpec]
    profiles: dict[str, tuple[str, list[str]]]
    thresholds: dict

    def profile_gates(self, profile: str) -> list[str]:
        return self.profiles[profile][1]


def load_policy(path: Path | None = None) -> Policy:
    source = path or Path(__file__).with_name("required_gates.json")
    data = json.loads(source.read_text(encoding="utf-8"))
    gates = {item["id"]: GateSpec(item["id"], item["title"], item["stage"]) for item in data["gates"]}
    profiles = {name: (spec["title"], list(spec["gates"])) for name, spec in data["profiles"].items()}
    for name, (_title, gate_ids) in profiles.items():
        unknown = [gate for gate in gate_ids if gate not in gates]
        if unknown:
            raise ValueError(f"profile {name} names unknown gates {unknown}")
    return Policy(
        version=data["policy_version"],
        signer_workflow=data["required_signer_workflow"],
        gates=gates,
        profiles=profiles,
        thresholds=data["thresholds"],
    )


@lru_cache(maxsize=1)
def current_policy() -> Policy:
    return load_policy()
