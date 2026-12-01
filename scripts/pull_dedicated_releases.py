#!/usr/bin/env python3
"""Pull and verify published dedicated SWORD releases; never publish or mutate a source repository."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+\Z")
DIGEST = re.compile(r"[a-f0-9]{64}\Z")
LIMIT = 100 * 1024 * 1024

def gh(*args):
    return subprocess.check_output(["gh", *args], text=True, timeout=180)

def verify_package(path, digest, size, sword_id):
    if not DIGEST.fullmatch(digest) or type(size) is not int or not 0 < size <= LIMIT:
        raise ValueError("Invalid package declaration")
    if path.stat().st_size != size or hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Package checksum or size mismatch")
    with ZipFile(path) as archive:
        members = archive.infolist()
        names = [m.filename for m in members]
        if len(set(names)) != len(names) or sum(m.file_size for m in members) > 400 * 1024 * 1024:
            raise ValueError("Duplicate or oversized ZIP members")
        for m in members:
            parts = m.filename.split("/")
            if any(p in ("", ".", "..") for p in parts) or "\\" in m.filename or m.is_dir() or (m.external_attr >> 16) & 0o170000 not in (0, 0o100000):
                raise ValueError("Unsafe ZIP member")
            if m.filename != f"mods.d/{sword_id.lower()}.conf" and not m.filename.startswith("modules/"):
                raise ValueError("Unexpected ZIP member")
        conf = archive.read(f"mods.d/{sword_id.lower()}.conf").decode("utf-8-sig")
        if not any(line.strip() == f"[{sword_id}]" for line in conf.splitlines()):
            raise ValueError("SWORD identity mismatch")
        if archive.testzip() is not None:
            raise ValueError("Corrupt ZIP member")
    return conf

def pull(root, output):
    registry = json.loads((root / "config/dedicated-repositories.json").read_text())
    if registry["schema_version"] != 1:
        raise ValueError("Unsupported registry")
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for repo, modules in registry["repositories"].items():
        if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
            raise ValueError("Invalid repository")
        releases = json.loads(gh("api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100"))
        for module in modules:
            prefix = module["baseline_tag"].removesuffix(module["baseline_version"])
            candidates = []
            for release in (r for page in releases for r in page):
                tag = release["tag_name"]
                version = tag.removeprefix(prefix)
                if release["draft"] or release["prerelease"] or not tag.startswith(prefix) or not VERSION.fullmatch(version):
                    continue
                candidates.append((tuple(map(int, version.split("."))), version, tag))
            baseline = tuple(map(int, module["baseline_version"].split(".")))
            candidates = [c for c in candidates if c[0] >= baseline]
            if not candidates:
                results.append({"module_id": module["module_id"], "status": "no_dedicated_release"})
                continue
            _, version, tag = max(candidates)
            name = f"{module['sword_id']}-{version}.zip"
            if not re.fullmatch(r"[A-Za-z0-9_-]+-[0-9]+\.[0-9]+\.[0-9]+\.zip", name):
                raise ValueError("Unsafe asset name")
            with tempfile.TemporaryDirectory() as work:
                tmp = Path(work)
                for asset in (name, "RELEASE_PROVENANCE.json", "SOURCE_VALIDATION.json", "SHA256SUMS.txt"):
                    gh("release", "download", tag, "--repo", repo, "--pattern", asset, "--dir", work)
                proof = json.loads((tmp / "RELEASE_PROVENANCE.json").read_text())
                evidence = tmp / "SOURCE_VALIDATION.json"
                if any(proof.get(k) != v for k,v in {"schema_version":1,"tag":tag,"module_id":module["module_id"],"sword_id":module["sword_id"],"version":version}.items()):
                    raise ValueError("Release identity mismatch")
                auth = proof["authorization"]
                if not all(isinstance(auth.get(k),str) and auth[k].strip() for k in ("reviewed_by","decision","evidence_url","source_rights")) or "PENDING" in auth["reviewed_by"].upper():
                    raise ValueError("Missing approval declaration")
                if hashlib.sha256(evidence.read_bytes()).hexdigest() != proof["source_validation_sha256"] or json.loads(evidence.read_text()).get("status") != "validated":
                    raise ValueError("Source evidence mismatch")
                digest, size = proof["package_sha256"], proof["package_size_bytes"]
                if (tmp / "SHA256SUMS.txt").read_text().split() != [digest, name]:
                    raise ValueError("Checksum manifest mismatch")
                if version == module["baseline_version"] and (digest != module["baseline_sha256"] or size != module["baseline_size_bytes"]):
                    raise ValueError("Historical baseline changed")
                conf = verify_package(tmp / name, digest, size, module["sword_id"])
                if not any(line.strip() == f"Version={version}" for line in conf.splitlines()):
                    raise ValueError("SWORD version mismatch")
                (output / name).write_bytes((tmp / name).read_bytes())
                results.append({"module_id":module["module_id"],"repository":repo,"tag":tag,"version":version,"sha256":digest,"size_bytes":size,"status":"verified"})
    (output / "receipt.json").write_text(json.dumps(results, indent=2) + "\n")
    return results

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(pull(ROOT, args.output), indent=2))
