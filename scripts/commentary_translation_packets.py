#!/usr/bin/env python3
"""Bounded commentary translation packets, structural checks and issue sync.

No editorial decisions or publication; source OSIS remains authoritative.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
from hashlib import sha1, sha256
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import tempfile

from lxml import etree
from source_osis_inventory import _read_source, _source_tree, OSIS

KEY = re.compile(r"[1-4]?[A-Za-z][A-Za-z0-9]*\.[1-9][0-9]*")


def chapters(root):
    result = {}
    for node in root.iter():
        if node.tag != OSIS + "chapter" and not (
            node.tag == OSIS + "div" and node.get("type") == "chapter"
        ):
            continue
        if node.get("sID") or node.get("eID"):
            continue
        key = node.get("osisID", "")
        if not KEY.fullmatch(key) or key in result or any(
            parent in result.values() for parent in node.iterancestors()
        ):
            raise ValueError(f"Invalid, duplicate or nested chapter: {key}")
        result[key] = node
    if not result:
        raise ValueError("No container chapters found")
    return result


def xml(node):
    return etree.tostring(node, encoding="unicode", with_tail=False)


def signature(node):
    """Structure, attributes and order; no claim about semantic equivalence."""
    return (node.tag, tuple(sorted(node.attrib.items())),
            tuple(signature(child) for child in node))


def read(path, expected):
    raw = _read_source(Path(path))
    if sha256(raw).hexdigest() != expected:
        raise ValueError(f"Source hash mismatch: {path}")
    return _source_tree(raw)


def audit_text(node):
    """Readable audit projection, not an authoritative source or reverse map."""
    def visit(element):
        if element.get("annotateRef") and not (
            element.get("sID") or element.get("eID")
        ):
            yield "\n[" + element.get("annotateRef") + "]\n"
        if element.tag in {OSIS + "title", OSIS + "p", OSIS + "row"}:
            yield "\n"
        if element.tag == OSIS + "div" and element.get("type") == "x-p" and element.get("sID"):
            yield "\n"
        if element.text:
            yield element.text
        for child in element:
            yield from visit(child)
            if child.tail:
                yield child.tail
        if element.get("osisRef"):
            yield " [" + element.get("osisRef") + "]"
        if element.tag == OSIS + "cell":
            yield " | "
        if element.tag in {OSIS + "title", OSIS + "p", OSIS + "row"}:
            yield "\n"
    return "\n".join(" ".join(line.split()) for line in "".join(visit(node)).splitlines() if line.strip())


def extract(args):
    modern = read(args.modern, args.modern_sha)
    classic = read(args.classic, args.classic_sha)
    left, right = chapters(modern), chapters(classic)
    if list(left) != list(right):
        raise ValueError("Chapter order/coverage differs; editorial review required")
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=False)
    for key in left:
        packet = {"chapter": key, "modern_osis": xml(left[key]),
                  "classic_reading": audit_text(right[key])}
        (output / (key + ".json")).write_text(
            json.dumps(packet, ensure_ascii=False) + "\n", encoding="utf-8")
    outside = []
    for label, root, mapping in (("modern", modern, left), ("classic", classic, right)):
        selected = set(mapping.values())
        for node in root.iter():
            if any(p in selected for p in node.iterancestors()):
                continue
            if node in selected:
                if (node.tail or "").strip():
                    outside.append({"source": label, "path": root.getroottree().getpath(node), "tail": node.tail})
                continue
            if (node.text or "").strip() or (node.tail or "").strip():
                outside.append({"source": label, "path": root.getroottree().getpath(node),
                                "text": node.text, "tail": node.tail})
    (output / "manifest.json").write_text(json.dumps({
        "modern_sha256": args.modern_sha, "classic_sha256": args.classic_sha,
        "chapters": list(left), "outside_chapter_text": outside,
        "note": "Outside-chapter material requires explicit editorial review; audit reading is a projection."
    }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"chapters": len(left), "outside_text_nodes": len(outside)}))


def restoration_plan(args, source):
    """Load explicitly documented, source-pinned additive chapter exceptions.

    The ledger is editorial evidence, not automatic proof of its authority.
    Only exact standalone child insertions are supported; no removals, moves
    or attribute overrides of the pinned source are permitted.
    """
    path = getattr(args, "restorations", None)
    if path is None:
        return {}
    ledger = json.loads(Path(path).read_text(encoding="utf-8"))
    plan = ledger["structural_restorations"]
    if plan["schema_version"] != 1 or plan["modern_sha256"] != args.modern_sha:
        raise ValueError("Restoration plan version/source pin mismatch")
    result = {}
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    for record in plan["records"]:
        key, index = record["chapter"], record["child_index"]
        if (key not in source or type(index) is not int or index < 0
                or type(record["source_issue"]) is not int or record["source_issue"] <= 0
                or not record["source_evidence"].strip()):
            raise ValueError(f"Invalid restoration record: {key}")
        # Inherit the normal OSIS namespace for fragments stored in the ledger.
        wrapper = etree.fromstring(
            ('<wrapper xmlns="' + OSIS[1:-1] + '">' +
             record["added_xml"] + '</wrapper>').encode("utf-8"), parser)
        if (len(wrapper) != 1 or (wrapper.text or "").strip()
                or (wrapper[0].tail or "").strip()):
            raise ValueError(f"Restoration must be exactly one child: {key}")
        node = wrapper[0]
        if any(not isinstance(n.tag, str) or not n.tag.startswith(OSIS)
               for n in node.iter()):
            raise ValueError(f"Non-OSIS node in restoration: {key}")
        entries = result.setdefault(key, {})
        if index in entries:
            raise ValueError(f"Duplicate restoration index: {key}/{index}")
        entries[index] = node
    for key, entries in result.items():
        for offset, index in enumerate(sorted(entries)):
            if index > len(source[key]) + offset:
                raise ValueError(f"Restoration index out of bounds: {key}/{index}")
    return result


def revision_plan(args, source):
    """Read ordered, source-pinned stages of exact reversible editorial receipts.

    Each stage may span several evidence files. All records for one chapter
    in one stage must identify the same pre-stage Git blob. No edition-specific
    exceptions or structural bypasses are allowed.
    """
    path = getattr(args, "revisions", None)
    if path is None:
        return {}
    path = Path(path)
    ledger = json.loads(path.read_text(encoding="utf-8"))
    if ledger["schema_version"] != 1 or ledger["modern_sha256"] != args.modern_sha:
        raise ValueError("Revision plan version/source pin mismatch")
    result = {}
    seen_files = set()
    for stage in ledger["stages"]:
        if not stage["evidence_files"]:
            raise ValueError("Empty revision stage")
        grouped = {}
        for entry in stage["evidence_files"]:
            relative = Path(entry["path"])
            evidence = path.parent / relative
            if (relative.is_absolute() or ".." in relative.parts
                    or not evidence.resolve().is_relative_to(path.parent.resolve())
                    or evidence in seen_files or evidence.is_symlink()):
                raise ValueError("Invalid or duplicate revision evidence path")
            seen_files.add(evidence)
            records = json.loads(evidence.read_text(encoding="utf-8"))[entry["records_key"]]
            if not isinstance(records, list) or not records:
                raise ValueError("Empty or invalid revision evidence")
            for record in records:
                key, blob = record["chapter"], record["original_blob"]
                before, after = record["before"], record["after"]
                if (key not in source or not isinstance(blob, str)
                        or not re.fullmatch(r"[0-9a-f]{40}", blob)
                        or not isinstance(before, str) or not isinstance(after, str)
                        or not before or not after or before == after):
                    raise ValueError(f"Invalid revision receipt: {key}")
                prior, edits = grouped.setdefault(key, (blob, []))
                pair = (before.encode("utf-8"), after.encode("utf-8"))
                if prior != blob or pair in edits:
                    raise ValueError(f"Inconsistent or duplicate revision receipt: {key}")
                edits.append(pair)
        for key, stage_data in grouped.items():
            result.setdefault(key, []).append(stage_data)
    if not result:
        raise ValueError("Empty revision plan")
    return result


def git_blob_sha(data):
    return sha1(b"blob " + str(len(data)).encode("ascii") + b"\0" + data).hexdigest()


def project_revisions(data, stages):
    """Reverse exact edits on a private copy and verify each whole prior blob."""
    for expected, edits in reversed(stages):
        for before, after in reversed(edits):
            if data.count(after) != 1:
                raise ValueError("Missing or nonunique exact revision anchor")
            data = data.replace(after, before, 1)
        if git_blob_sha(data) != expected:
            raise ValueError("Reversed manuscript does not match recorded prior Git blob")
    return data


def parse_manuscript(file, parser, stages):
    """Parse both the actual manuscript and its strictly checked projection."""
    raw = _read_source(file)
    actual = etree.parse(BytesIO(raw), parser)
    if actual.docinfo.doctype or actual.docinfo.internalDTD or actual.docinfo.externalDTD:
        raise ValueError("DOCTYPE in manuscript")
    if any(isinstance(node, etree._Entity) for node in actual.getroot().iter()):
        raise ValueError("Unresolved entity in manuscript")
    if not stages:
        return actual, actual
    projected = etree.parse(BytesIO(project_revisions(raw, stages)), parser)
    return actual, projected


def exact_content(node):
    """Compare restored markup and text, ignoring only outer formatting tail."""
    return (node.tag, tuple(sorted(node.attrib.items())), node.text,
            tuple((exact_content(child), child.tail) for child in node))


def check_fragment(target, source, additions):
    """Validate all additions exactly, then retain the original strict check."""
    if target.docinfo.doctype:
        raise ValueError("DOCTYPE in manuscript")
    root = target.getroot()
    # Copy before removing documented additions; assembly uses the original.
    projected = etree.fromstring(etree.tostring(root, with_tail=False),
                                 etree.XMLParser(resolve_entities=False, no_network=True))
    for index, expected in sorted(additions.items(), reverse=True):
        if (index >= len(projected)
                or exact_content(projected[index]) != exact_content(expected)
                or (projected[index].tail or "").strip()):
            raise ValueError(f"Missing, misplaced or changed restoration at index {index}")
        projected.remove(projected[index])
    if signature(projected) != signature(source):
        raise ValueError("Structure/attributes differ from pinned source")


def check(args):
    root = read(args.modern, args.modern_sha)
    source = chapters(root)
    plan = restoration_plan(args, source)
    revisions = revision_plan(args, source)
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    files = sorted(Path(args.manuscripts).glob("*.xml"))
    if not files:
        raise ValueError("No manuscript fragments found")
    if (set(plan) | set(revisions)) - {file.stem for file in files}:
        raise ValueError("Declared restorations or revisions missing from manuscript inventory")
    for file in files:
        if file.stem not in source:
            raise ValueError(f"Unexpected manuscript: {file.name}")
        try:
            _, projected = parse_manuscript(file, parser, revisions.get(file.stem, []))
            check_fragment(projected, source[file.stem], plan.get(file.stem, {}))
        except ValueError as exc:
            raise ValueError(f"{file.name}: {exc}") from exc
    print(json.dumps({"checked_fragments": len(files),
                      "checked_restorations": sum(map(len, plan.values())),
                      "checked_revision_receipts": sum(len(edits) for stages in revisions.values() for _, edits in stages),
                      "semantic_review": False}))


def template_from_header(source_root, header_path, language):
    """Replace only the header and work identity of a chapter-only source.

    Reject any non-chapter body text rather than silently copying untranslated
    prose. The explicit reviewed target header owns the target work identity;
    all non-header structural nodes and attributes are retained.
    """
    template = deepcopy(source_root)
    text = template.find(OSIS + "osisText")
    if len(template) != 1 or text is None:
        raise ValueError("Expected exactly one OSIS text")
    old_header = text.find(OSIS + "header")
    if old_header is None or len(text.findall(OSIS + "header")) != 1 or text[0] is not old_header:
        raise ValueError("Expected exactly one leading source header")
    chapter_nodes = set(chapters(template).values())
    for node in template.iter():
        if node is old_header or any(a is old_header or a in chapter_nodes for a in node.iterancestors()):
            continue
        if not isinstance(node.tag, str):
            raise ValueError("Non-chapter XML node requires explicit target template")
        if (node.tail or "").strip() or (node not in chapter_nodes and (node.text or "").strip()):
            raise ValueError("Non-chapter text requires explicit target template")
    if (old_header.tail or "").strip():
        raise ValueError("Non-chapter text follows source header")
    raw = _read_source(Path(header_path))
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    target_text = etree.fromstring(raw, parser)
    if (target_text.getroottree().docinfo.doctype
            or target_text.tag != OSIS + "osisText" or len(target_text) != 1
            or target_text[0].tag != OSIS + "header"
            or (target_text.text or "").strip() or (target_text[0].tail or "").strip()
            or any(not isinstance(node.tag, str) or not node.tag.startswith(OSIS)
                   for node in target_text.iter())):
        raise ValueError("Expected standalone target osisText with only an OSIS header")
    lang_attr = "{http://www.w3.org/XML/1998/namespace}lang"
    mutable = {lang_attr, "osisIDWork"}
    if ({k: v for k, v in text.attrib.items() if k not in mutable}
            != {k: v for k, v in target_text.attrib.items() if k not in mutable}):
        raise ValueError("Target header changes non-identity OSIS text attributes")
    work_id = target_text.get("osisIDWork", "")
    if (target_text.get(lang_attr) != language
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9._-]*", work_id)
            or work_id == text.get("osisIDWork")):
        raise ValueError("Target requires distinct work identity and selected language")
    works = target_text[0].findall(OSIS + "work")
    ids = [w.get("osisWork") for w in works]
    if ids.count(work_id) != 1 or len(ids) != len(set(ids)) or not all(ids):
        raise ValueError("Target header work identity must match osisIDWork exactly once")
    work = next(w for w in works if w.get("osisWork") == work_id)
    if not any((t.text or "").strip() for t in work.findall(OSIS + "title")):
        raise ValueError("Target work title required")
    text.set(lang_attr, language)
    text.set("osisIDWork", work_id)
    new_header = deepcopy(target_text[0])
    new_header.tail = old_header.tail
    text.replace(old_header, new_header)
    return template


def assemble(args):
    """Assemble a complete editorial candidate, never an approved module."""
    source_root = read(args.modern, args.modern_sha)
    source = chapters(source_root)
    plan = restoration_plan(args, source)
    revisions = revision_plan(args, source)
    header = getattr(args, "header", None)
    if header:
        if getattr(args, "template", None):
            raise ValueError("Choose target template or header, not both")
        template = template_from_header(source_root, header, args.language)
    else:
        template = _source_tree(_read_source(Path(args.template)))
    target = chapters(template)
    if list(source) != list(target):
        raise ValueError("Target template chapter order/coverage differs")
    text = template.find(OSIS + "osisText")
    if text is None or text.get("{http://www.w3.org/XML/1998/namespace}lang") != args.language:
        raise ValueError("Template must carry the explicitly selected target language")
    # The separately reviewed target template owns header and non-chapter
    # content. This command cannot decide or certify those translations.
    files = {p.stem: p for p in Path(args.manuscripts).glob("*.xml")}
    if set(files) != set(source):
        raise ValueError("Incomplete or unexpected chapter manuscript inventory")
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False)
    for key, old in target.items():
        try:
            fragment, projected = parse_manuscript(files[key], parser, revisions.get(key, []))
            replacement = fragment.getroot()
            check_fragment(projected, source[key], plan.get(key, {}))
        except ValueError as exc:
            raise ValueError(f"{key}: {exc}") from exc
        if signature(old) != signature(source[key]):
            raise ValueError(f"Template structure/attributes differ: {key}")
        replacement.tail = old.tail
        old.getparent().replace(old, replacement)
    output = Path(args.output)
    data = etree.tostring(template, encoding="UTF-8", xml_declaration=True)
    # Exclusive output creation: no source or previously reviewed file overwritten.
    with output.open("xb") as handle:
        handle.write(data)
    print(json.dumps({"assembled_chapters": len(source), "editorial_candidate": True,
                      "semantic_review": False, "publication": False}))


TASK = re.compile(r"^- \[([ x])\] (\d+) — (Translation|Editorial audit)$")
HEADING = re.compile(r"^### (.+)$")


def sync_body(body, progress):
    """Preserve all non-checklist lines, release gates and owner prose."""
    completed = {tuple(x) for x in progress["completed"]}
    if len(completed) != len(progress["completed"]):
        raise ValueError("Duplicate progress record")
    if any(kind not in ("Translation", "Editorial audit") for _, _, kind in completed):
        raise ValueError("Unknown progress task")
    if any((book, ch, "Translation") not in completed for book, ch, kind in completed if kind == "Editorial audit"):
        raise ValueError("Audit without translation")
    seen = set()
    book = None
    lines = []
    for line in body.splitlines(keepends=True):
        raw = line.rstrip("\r\n")
        heading = HEADING.fullmatch(raw)
        if heading:
            book = heading[1]
        task = TASK.fullmatch(raw)
        if task:
            key = (book, int(task[2]), task[3])
            if key in seen:
                raise ValueError("Duplicate issue task")
            seen.add(key)
            if task[1] == "x" and key not in completed:
                raise ValueError(f"Refusing to undo existing checkmark: {key}")
            raw = raw[:3] + ("x" if key in completed else " ") + raw[4:]
            line = raw + line[len(line.rstrip("\r\n")):]
        lines.append(line)
    if len(seen) != 2 * progress["total_chapters"] or not completed <= seen:
        raise ValueError("Issue/progress inventory mismatch")
    return "".join(lines)


def sync(args):
    progress = json.loads(Path(args.progress).read_text(encoding="utf-8"))
    repo, issue = progress["repository"], str(progress["issue"])
    def fetch():
        return json.loads(subprocess.check_output(
            ["gh", "issue", "view", issue, "--repo", repo, "--json", "body"], text=True))["body"]
    original = fetch()
    new = sync_body(original, progress)
    print(json.dumps({"changed": new != original,
                      "translated": sum(x[2] == "Translation" for x in progress["completed"]),
                      "audited": sum(x[2] == "Editorial audit" for x in progress["completed"])}))
    if not args.apply or new == original:
        return
    if fetch() != original:
        raise ValueError("Issue changed during sync; retry after reconciliation")
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "body.md"
        path.write_text(new, encoding="utf-8")
        subprocess.run(["gh", "issue", "edit", issue, "--repo", repo,
                        "--body-file", str(path)], check=True)
    if fetch() != new:
        raise ValueError("Issue post-write verification failed")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    subs = cli.add_subparsers(required=True)
    e = subs.add_parser("extract")
    for name in ("modern", "modern-sha", "classic", "classic-sha", "output"):
        e.add_argument("--" + name, required=True)
    e.set_defaults(run=extract)
    c = subs.add_parser("check")
    for name in ("modern", "modern-sha", "manuscripts"):
        c.add_argument("--" + name, required=True)
    c.add_argument("--restorations", help="Source-pinned editorial ledger of exact additive exceptions")
    c.add_argument("--revisions", help="Source-pinned manifest of ordered exact revision receipts")
    c.set_defaults(run=check)
    a = subs.add_parser("assemble")
    for name in ("modern", "modern-sha", "manuscripts", "language", "output"):
        a.add_argument("--" + name, required=True)
    target = a.add_mutually_exclusive_group(required=True)
    target.add_argument("--template", help="Reviewed full target OSIS template")
    target.add_argument("--header", help="Reviewed standalone target osisText/header; chapter-only source body")
    a.add_argument("--restorations", help="Source-pinned editorial ledger of exact additive exceptions")
    a.add_argument("--revisions", help="Source-pinned manifest of ordered exact revision receipts")
    a.set_defaults(run=assemble)
    s = subs.add_parser("sync")
    s.add_argument("--progress", required=True)
    s.add_argument("--apply", action="store_true")
    s.set_defaults(run=sync)
    args = cli.parse_args()
    args.run(args)


if __name__ == "__main__":
    main()
