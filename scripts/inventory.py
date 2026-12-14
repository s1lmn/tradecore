"""Generate the reviewable dependency list and the API contract from pinned sources."""

import csv
import json
from importlib.metadata import metadata
from pathlib import Path

from api.main import app

ROOT = Path(__file__).resolve().parents[1]


def packages(name: str) -> dict:
    lines = (ROOT / name).read_text().splitlines()
    return dict(
        line.split("==", 1) for line in lines if line and not line.startswith(("#", " ")) and "==" in line
    )


def write():
    prod = packages("requirements.txt")
    dev = packages("requirements-dev.txt")
    local = packages("requirements-local.txt")
    with (ROOT / "docs" / "dependencies.csv").open("w", encoding="utf-8", newline="") as handle:
        out = csv.writer(handle)
        out.writerow(["ecosystem", "module", "version", "usage", "license"])
        for key, version in sorted((dev | local).items()):
            m = metadata(key)
            if m["Version"] != version:
                raise ValueError("Environment lock mismatch: " + key)
            value = m.get("License-Expression") or m.get("License")
            if key == "pgserver" and version == "0.1.4":
                value = "Apache-2.0"  # Wheel: pgserver-0.1.4.dist-info/LICENSE
            if not value or value == "UNKNOWN" or len(value) > 140:
                values = [
                    c.rsplit(" :: ", 1)[-1] for c in m.get_all("Classifier", []) if c.startswith("License :: ")
                ]
                value = " / ".join(values) or (value or "Check package license").splitlines()[0][:110]
            out.writerow(
                [
                    "pypi",
                    key,
                    version,
                    "runtime" if key in prod else ("local" if key in local else "test"),
                    value.strip(),
                ]
            )
        lock = json.loads((ROOT / "web" / "package-lock.json").read_text())
        for name, item in lock["packages"].items():
            if not name:
                continue
            out.writerow(
                [
                    "npm",
                    name.rsplit("node_modules/", 1)[1],
                    item["version"],
                    "dev" if item.get("dev") else "runtime/optional",
                    item.get("license") or "Check package license",
                ]
            )
    (ROOT / "docs" / "openapi.json").write_text(json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    write()
