"""Review a modern-English derivative of an attested historical SWORD commentary.

This is not a stock-byte or a source-identical OSIS validation route.
The distinct modern manuscripts and approved editorial overlay must be tracked
separately.  Native payload members are bound to a previous successful
compiled/editorial reader build, and publication metadata is explicitly
reviewed.  The signed-off CI record remains a prerequisite, not a substitute
for inspecting the original source and the human publication decision.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from reviewed_compiled_commentary_rebuild import (zcom_payload_paths,
                                                checked_zcom_payload_files)

SHA = re.compile(r"[0-9a-f]{64}\Z")



def verify_header_only_revision(directory, root, metadata, plan, proof, artifact):
    """Bind a reversible OSIS work-header repair to the prior approved source.

    The historical modernization and binary attestations remain unchanged.
    Only the order of complete header metadata elements and the explicitly
    listed distribution configuration fields may change.
    """
    from lxml import etree
    revision = plan["header_revision"]
    if proof.get("header_revision") != revision or artifact.get("header_revision") != revision:
        raise ValueError("Header revision binding differs")
    previous = revision["previous_version"]
    current = metadata["version"]
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v) for v in (previous,current)) or tuple(map(int,previous.split("."))) >= tuple(map(int,current.split("."))):
        raise ValueError("Invalid header revision version sequence")
    ident = metadata["id"]
    language = metadata["language"]
    if not re.fullmatch(r"[a-z0-9-]+",ident) or not re.fullmatch(r"[a-z]{2,3}",language):
        raise ValueError("Unsafe revision identity")
    edition = root/"sources/cleaned/commentaries"/language/ident
    archive = edition/"editorial/evidence"/("release-"+previous)
    def pinned(name, field):
        path = archive/name
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 1_000_000:
            raise ValueError("Prior release evidence missing")
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != revision[field]:
            raise ValueError("Prior release evidence hash differs: "+name)
        return raw
    old_plan = json.loads(pinned("review-manifest.json","previous_review_sha256"))
    old_proof = json.loads(pinned("SOURCE_VALIDATION.json","previous_proof_sha256"))
    old_artifact = json.loads(pinned("RELEASE_ARTIFACT_PROOF.json","previous_artifact_sha256"))
    old_meta = json.loads(pinned("metadata.json","previous_metadata_sha256"))
    old_conf = pinned("module.conf","previous_conf_sha256")
    receipt_name = revision["receipt_name"]
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9-]+\.json",receipt_name):
        raise ValueError("Unsafe header revision evidence path")
    receipt_path = edition/"editorial/evidence"/receipt_name
    if receipt_path.is_symlink() or not receipt_path.is_file() or receipt_path.stat().st_size > 1_000_000:
        raise ValueError("Missing revision evidence")
    receipt_raw = receipt_path.read_bytes()
    if hashlib.sha256(receipt_raw).hexdigest() != revision["receipt_sha256"]:
        raise ValueError("Header revision evidence checksum differs")
    results = json.loads(receipt_raw)["results"]
    ledger = results["MODERN_HEADER_TRIAL"]
    native = results["MODERN_HEADER_NATIVE_TRIAL"]
    if (ledger["source_sha256"] != old_plan["source_approved_osis_sha256"]
            or ledger["candidate_sha256"] != revision["candidate_source_sha256"]
            or ledger["official_schema_validated"] is not True
            or ledger["source_reversible"] is not True
            or ledger["body_byte_identical"] is not True
            or ledger["brnp"]["finding_count"] != 0
            or native["all_raw_equal"] is not True or native["links_equal"] is not True
            or any(native[k] != [] for k in ("changed_keys","extra_keys","missing_keys"))):
        raise ValueError("Missing exact source/native revision evidence")
    source = edition/(ident+".osis.xml")
    if source.is_symlink() or not source.is_file() or source.stat().st_size > 128*1024*1024:
        raise ValueError("Missing corrected canonical source")
    raw = source.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ledger["candidate_sha256"]:
        raise ValueError("Corrected canonical source SHA256 differs")
    offset = ledger["offset"]
    before, after = ledger["before"].encode(), ledger["after"].encode()
    if (type(offset) is not int or offset < 0 or len(before) != len(after)
            or raw[offset:offset+len(after)] != after or offset+len(after)>raw.index(b"</header>")):
        raise ValueError("Header correction is not localized to metadata")
    restored = raw[:offset]+before+raw[offset+len(after):]
    if hashlib.sha256(restored).hexdigest()!=ledger["source_sha256"]:
        raise ValueError("Header reversal does not recover approved source")
    ns = "{http://www.bibletechnologies.net/2003/OSIS/namespace}"
    parser = etree.XMLParser(resolve_entities=False,no_network=True,load_dtd=False)
    a,b=(etree.fromstring(value,parser) for value in (restored,raw))
    def split_header(tree):
        text=tree.find(ns+"osisText")
        header=text.find(ns+"header")
        if header is None or len(header)!=1 or header[0].tag!=ns+"work":
            raise ValueError("Unsupported work-header shape")
        work=header[0]
        children=sorted(etree.tostring(e) for e in work)
        for e in list(work):work.remove(e)
        return children,etree.tostring(tree)
    if split_header(a)!=split_header(b):
        raise ValueError("Header repair changes metadata content or authorial body")
    # Historical exact approval remains pinned. Only release metadata may vary.
    if plan != dict(old_plan,version=current,header_revision=revision):
        raise ValueError("Historical editorial review changed")
    if proof != dict(old_proof,curated_version=current,header_revision=revision):
        raise ValueError("Historical source proof changed")
    old_title=old_meta["title"]["en"]
    new_title=revision["new_display_name"]
    if not isinstance(new_title,str) or not new_title.strip() or any(c in new_title for c in "\r\n"):
        raise ValueError("Unsafe display name")
    new_meta=dict(old_meta,version=current,title=dict(old_meta["title"],en=new_title))
    if metadata != new_meta:
        raise ValueError("Unrelated metadata changed")
    conf_name="mods.d/"+metadata["sword_id"].lower()+".conf"
    if hashlib.sha256(old_conf).hexdigest()!=old_artifact["payload_sha256"][conf_name]:
        raise ValueError("Previous native configuration differs")
    expected=old_conf
    source_url="https://github.com/icfmp/Bible-Resources/blob/main/sources/cleaned/commentaries/"+language+"/"+ident+"/"+ident+".osis.xml"
    for before,after in (
        (("Version="+previous+"\n").encode(),("Version="+current+"\n").encode()),
        (("Description="+old_title+"\n").encode(),("Description="+new_title+"\n").encode()),
        (("TextSource="+revision["old_text_source"]+"\n").encode(),("TextSource="+source_url+"\n").encode()),
    ):
        if expected.count(before)!=1:
            raise ValueError("Ambiguous configuration change")
        expected=expected.replace(before,after,1)
    conf_path=directory/"payload"/conf_name
    if conf_path.is_symlink() or conf_path.read_bytes()!=expected:
        raise ValueError("Configuration changed beyond authorized metadata")
    expected_artifact=dict(old_artifact,header_revision=revision,payload_sha256=dict(old_artifact["payload_sha256"]))
    expected_artifact["payload_sha256"][conf_name]=hashlib.sha256(expected).hexdigest()
    if artifact!=expected_artifact:
        raise ValueError("Historical native binary proof changed")



def verify_translation_release(directory, root, metadata, conf, plan, proof, artifact):
    """Bind a reviewed translation to its exact source, audited native corpus and payload.

    No translation is approved here. The explicit owner decisions and successful
    source/native/reader receipts are required inputs, not inferred from hashes.
    The original English modernization retains its historical proof contract.
    """
    def require(condition, message):
        if not condition:
            raise ValueError(message)

    def pin(spec, *, prefix, limit=128 * 1024 * 1024):
        name = spec["path"]
        rel = Path(name)
        require(not rel.is_absolute() and ".." not in rel.parts
                and name.startswith(prefix) and rel.as_posix() == name,
                "Unsafe translation evidence path")
        path = root / rel
        require(not any((root / Path(*rel.parts[:i])).is_symlink()
                        for i in range(1, len(rel.parts) + 1))
                and path.is_file() and path.stat().st_size <= limit,
                "Missing or unsafe translation evidence")
        raw = path.read_bytes()
        require(hashlib.sha256(raw).hexdigest() == spec["sha256"],
                "Translation evidence SHA256 differs: " + name)
        return raw

    def run_url(value):
        return isinstance(value, str) and re.fullmatch(
            r"https://github\.com/[^/]+/[^/]+/actions/runs/[1-9][0-9]*", value)

    def approval_url(value):
        return isinstance(value, str) and re.fullmatch(
            r"https://github\.com/[^/]+/[^/]+/(?:issues|pull)/[1-9][0-9]*(?:#issuecomment-[1-9][0-9]*)?", value)

    ident, sid, lang = metadata["id"], metadata["sword_id"], metadata["language"]
    require(re.fullmatch(r"[a-z][a-z0-9-]+", ident)
            and re.fullmatch(r"[a-z]{2,3}", lang)
            and directory.name == ident, "Unsafe translation identity")
    require(plan["schema_version"] == 1
            and plan["status"] == "owner_authorized_for_release"
            and plan["module_id"] == ident and plan["sword_id"] == sid
            and plan["version"] == metadata["version"]
            and plan["language"] == lang
            and metadata["category"] == "commentary"
            and metadata["quality"]["status"] == "approved"
            and metadata["quality"]["edition"] == "reader_optimized",
            "Translation review or metadata identity mismatch")
    auth = plan["authorization"]
    require(auth["approved_by"] == "Bible Resources project owner"
            and approval_url(auth["evidence_url"])
            and auth["editorial_approved"] is True
            and auth["publication_approved"] is True
            and auth["known_limitations_accepted"] is True,
            "Explicit translation editorial/publication authorization missing")
    rights = metadata["rights"]
    require(rights["redistribution_allowed"] is True
            and rights["derivatives_allowed"] is True
            and rights["license"] == conf.get("DistributionLicense")
            and rights["evidence_url"] == auth["rights_evidence_url"]
            and approval_url(auth["rights_evidence_url"]),
            "Translation rights not cleared")
    components = plan["rights_components"]
    require(set(components) == {"drafting_source", "authorial_witness",
                                "translation", "secondary_material"}
            and all(isinstance(v, dict) and v.get("cleared") is True
                    and isinstance(v.get("evidence_url"), str)
                    and v["evidence_url"].startswith("https://")
                    for v in components.values()),
            "Component-specific translation rights incomplete")
    require(conf.get("Version") == metadata["version"]
            and conf.get("Lang") == lang
            and conf.get("Versification") == metadata["versification"]
            and conf.get("ModDrv") == "zCom"
            and conf.get("CompressType") == "ZIP"
            and conf.get("BlockType") in ("BOOK", "CHAPTER", "VERSE")
            and conf.get("SourceType") == "OSIS"
            and conf.get("Encoding") == "UTF-8"
            and conf.get("DataPath") == "./modules/comments/zcom/" + sid.lower() + "/",
            "Translation native configuration mismatch")

    inputs = plan["sources"]
    require(set(inputs) == {"drafting_source", "authorial_witness"},
            "Translation source roles incomplete")
    for spec in inputs.values():
        require(spec["language"] != lang and isinstance(spec["edition"], str)
                and bool(spec["edition"].strip()), "Invalid translation source identity")
        pin(spec, prefix="sources/cleaned/commentaries/")
    edition = "sources/cleaned/commentaries/" + lang + "/" + ident + "/"
    source = plan["candidate"]
    pin(source, prefix=edition)
    native = json.loads(pin(plan["native_evidence"], prefix=edition + "editorial/",
                            limit=2_000_000))
    require(native["source_candidate"]["sha256"] == source["sha256"]
            and native["osis"]["sha256"] == source["sha256"]
            and native["schema"]["official_xsd_valid"] is True
            and native["schema"]["error_count"] == 0
            and native["run"]["conclusion"] == "success"
            and run_url(native["run"]["url"]), "Candidate source/native evidence mismatch")
    n = native["native"]
    require(type(n["expected_verse_keys"]) is int and n["expected_verse_keys"] > 0
            and n["actual_verse_keys"] == n["expected_verse_keys"]
            and n["missing_keys"] == n["extra_keys"] == 0
            and n["unparseable_unique_raw_bodies"] == 0
            and n["native_adjacent_range_links_missing"] == 0
            and not n["failure_counts"] and SHA.fullmatch(n["native_raw_corpus_sha256"]),
            "Incomplete native translation corpus audit")
    for scope, total in (("section", n["sections"]), ("intro", n["intro_and_outline_blocks"])):
        require(type(total) is int and total >= 0
                and (scope != "section" or total > 0)
                and all(n["checks"][scope + "_" + kind + "_pass"] == total
                        for kind in ("text", "reference", "note")),
                "Incomplete native source unit comparison")
    require(native["compiler"]["driver"] == conf["ModDrv"]
            and native["compiler"]["versification"] == metadata["versification"]
            and native["compiler"]["module_id"] == sid
            and native["compiler"]["direct_source_compilation"] is True
            and native["compiler"]["compiler_projection_changed"] is False,
            "Translation compiler source binding differs")
    require(proof["schema_version"] == 1
            and proof["status"] == "validated"
            and proof["source_kind"] == "reviewed_commentary_translation"
            and proof["candidate_sha256"] == source["sha256"]
            and proof["native_evidence_sha256"] == plan["native_evidence"]["sha256"]
            and proof["native_raw_corpus_sha256"] == n["native_raw_corpus_sha256"]
            and proof["source_inputs"] == inputs
            and proof["editorial_review"]["chapters_reviewed"] == native["osis"]["chapter_count"]
            and native["osis"]["chapter_count"] == native["osis"]["chapter_content_readback_matches"]
            and proof["editorial_review"]["owner_accepted"] is True
            and proof["editorial_review"]["evidence_url"] == auth["evidence_url"],
            "Incomplete translation source/editorial attestation")
    reader = proof["reader"]
    reader_receipt = json.loads(pin(reader["receipt"], prefix=edition + "editorial/",
                                    limit=2_000_000))
    # A separately retained reviewed reader receipt must bind to the same corpus.
    require(run_url(reader_receipt["run_url"])
            and reader_receipt["conclusion"] == "success"
            and reader_receipt["native_raw_corpus_sha256"] == n["native_raw_corpus_sha256"]
            and reader_receipt["candidate_sha256"] == source["sha256"]
            and type(reader_receipt["samples_passed"]) is int
            and reader_receipt["samples_passed"] > 0
            and reader_receipt["samples_passed"] == reader_receipt["samples_expected"],
            "Missing actual reader receipt")
    actual = checked_zcom_payload_files(directory / "payload", sid, conf["BlockType"])
    data = {m["path"]: m["sha256"] for m in native["compiler"]["members"]
            if not m["path"].startswith("mods.d/")}
    config = "mods.d/" + sid.lower() + ".conf"
    require(set(data) == set(actual) - {config}
            and artifact["schema_version"] == 1
            and artifact["candidate_sha256"] == source["sha256"]
            and artifact["native_evidence_sha256"] == plan["native_evidence"]["sha256"]
            and artifact["native_raw_corpus_sha256"] == n["native_raw_corpus_sha256"]
            and set(artifact["payload_sha256"]) == set(actual),
            "Translation binary binding incomplete")
    for name, path in actual.items():
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        require(digest == artifact["payload_sha256"][name]
                and (name == config or data[name] == digest),
                "Translation payload SHA256 differs: " + name)



def verify_editorial_revision_candidate(directory, root, metadata, conf, plan, proof, artifact):
    """Check a same-language commentary revision against pinned source and real QA.

    This technical check is also usable on unpublished staging trees. It grants
    no publication permission. The release dispatcher requires the separate
    owner authorization below. All other review routes retain their own gates.
    """
    import collections
    from commentary_translation_packets import chapters, OSIS
    from source_osis_inventory import _source_tree

    def require(ok, message):
        if not ok:
            raise ValueError(message)

    def digest(raw):
        return hashlib.sha256(raw).hexdigest()

    def pin(spec, prefix, limit=128 * 1024 * 1024):
        name = spec["path"]
        rel = Path(name)
        require(not rel.is_absolute() and ".." not in rel.parts
                and rel.as_posix() == name and name.startswith(prefix)
                and not any((root / Path(*rel.parts[:i])).is_symlink()
                            for i in range(1, len(rel.parts)+1)),
                "Unsafe revision evidence path")
        path = root / rel
        require(path.is_file() and path.stat().st_size <= limit,
                "Missing revision evidence")
        raw = path.read_bytes()
        require(digest(raw) == spec["sha256"], "Revision evidence SHA256 differs: " + name)
        return raw

    def run_url(value):
        return isinstance(value, str) and re.fullmatch(
            r"https://github\.com/[^/]+/[^/]+/actions/runs/[1-9][0-9]*", value)

    ident, sid, lang = metadata["id"], metadata["sword_id"], metadata["language"]
    require(re.fullmatch(r"[a-z][a-z0-9-]+", ident)
            and re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", sid)
            and re.fullmatch(r"[a-z]{2,3}", lang)
            and directory.name == ident, "Unsafe revision identity")
    edition = "sources/cleaned/commentaries/" + lang + "/" + ident + "/"
    require(plan["schema_version"] == 1
            and plan["source_kind"] == "reviewed_commentary_editorial_revision"
            and plan["module_id"] == ident and plan["sword_id"] == sid
            and plan["version"] == metadata["version"] and plan["language"] == lang
            and metadata["category"] == "commentary"
            and metadata["quality"]["edition"] == "reader_optimized",
            "Revision metadata identity mismatch")
    old_version = plan["previous_version"]
    current = plan["version"]
    require(all(re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+", v) for v in (old_version,current))
            and tuple(map(int,old_version.split("."))) < tuple(map(int,current.split("."))),
            "Invalid revision version sequence")
    require(conf.get("Version") == current and conf.get("Lang") == lang
            and conf.get("Versification") == metadata["versification"]
            and conf.get("ModDrv") == "zCom" and conf.get("CompressType") == "ZIP"
            and conf.get("BlockType") in ("BOOK","CHAPTER","VERSE")
            and conf.get("SourceType") == "OSIS" and conf.get("Encoding") == "UTF-8"
            and conf.get("DataPath") == "./modules/comments/zcom/" + sid.lower() + "/",
            "Revision native metadata mismatch")
    previous = plan["previous_source"]
    candidate = plan["candidate"]
    classic = plan["authorial_witness"]
    require(previous["path"] != candidate["path"]
            and previous["sha256"] != candidate["sha256"]
            and previous["language"] == lang and classic["language"] == lang,
            "Revision source roles differ")
    archive = edition + "editorial/releases/" + old_version + "/"
    old = pin(previous, archive)
    new = pin(candidate, edition)
    witness = pin(classic, "sources/cleaned/commentaries/")
    prior = plan["previous_release"]
    require(set(prior)=={"metadata","review_manifest","source_validation","artifact_proof","release_plan","configuration"},
            "Incomplete previous release archive")
    prev = {k:json.loads(pin(v,archive,2_000_000)) for k,v in prior.items() if k!="configuration"}
    old_conf = pin(prior["configuration"],archive,1_000_000)
    def approved_source(obj):
        return (obj.get("header_revision",{}).get("candidate_source_sha256")
                or obj.get("candidate_sha256") or obj.get("candidate",{}).get("sha256")
                or obj.get("source_approved_osis_sha256"))
    pm, pp, pv, pa, pl = (prev[k] for k in ("metadata","review_manifest","source_validation","artifact_proof","release_plan"))
    require(pm["id"]==pp["module_id"]==pl["module_id"]==ident
            and pm["sword_id"]==pp["sword_id"]==pl["sword_id"]==sid
            and pm["version"]==pp["version"]==pl["version"]==old_version
            and pm["language"]==lang and pm["quality"]["status"]=="approved"
            and pm["rights"]["redistribution_allowed"] is True
            and pm["rights"]["derivatives_allowed"] is True
            and pp["status"]=="owner_authorized_for_release" and pv["status"]=="validated"
            and approved_source(pp)==approved_source(pv)==digest(old)
            and SHA.fullmatch(pl["package_sha256"])
            and digest(old_conf)==pa["payload_sha256"]["mods.d/"+sid.lower()+".conf"],
            "Previous approved release archive does not bind source and identity")
    require(plan["source_approved_osis_sha256"]==digest(new)
            and proof["previous_release"]==prior,
            "Revision previous release or source binding differs")
    old_ch, new_ch, classic_ch = (chapters(_source_tree(raw)) for raw in (old,new,witness))
    require(list(old_ch) == list(new_ch) == list(classic_ch), "Revision chapter inventory differs")
    review = json.loads(pin(plan["validation"], edition + "editorial/", 2_000_000))
    rc = json.loads(pin(plan["package_receipt"], edition + "editorial/", 2_000_000))
    c, n = review["candidate"], review["native"]
    require(review["status"] == "success" and run_url(review["run_url"])
            and review["brnp_findings"] == 0
            and c["source_sha256"] == digest(old) and c["classic_sha256"] == digest(witness)
            and c["candidate_sha256"] == digest(new)
            and c["chapters"] == len(old_ch)
            and c["exact_reversible_anchors"] is True
            and c["unchanged_scopes_and_inherited_notes"] is True,
            "Revision source validation differs")
    # Replay every pinned, ordered operation on the previous released bytes.
    # The retained CI additionally verifies exact classic evidence and markup.
    grouped = collections.defaultdict(list)
    ids = set()
    counts = collections.Counter()
    for spec in plan["ledgers"]:
        ledger = json.loads(pin(spec, edition + "editorial/", 4_000_000))
        require(ledger["schema_version"] == 1 and ledger["modern_sha256"] == digest(old),
                "Revision ledger baseline differs")
        if spec["kind"] == "source":
            require(ledger["classic_sha256"] == digest(witness), "Revision witness differs")
        require(spec["kind"] in ("source","annotation"), "Unknown revision ledger role")
        for record in ledger["records"]:
            require(record["id"] not in ids and record["chapter"] in old_ch
                    and record["before"] and record["after"]
                    and record["before"] != record["after"], "Invalid revision operation")
            ids.add(record["id"])
            counts[spec["kind"]] += 1
            if spec["kind"] == "source":
                compact = lambda value: re.sub(r"\s+", "", value)
                actual = compact("".join(classic_ch[record["chapter"]].itertext()))
                require(record["classic_evidence"] and all(compact(p) in actual
                        for p in record["classic_evidence"]), "Revision classic evidence differs")
            grouped[record["chapter"]].append(record)
    require(counts["source"] == c["edits"] and counts["annotation"] == c["editorial_annotations"]
            and len(grouped) == c["changed_chapters"] and len(ids) > 0,
            "Revision operation inventory differs")
    chunks, cursor, ranges = [], 0, []
    for key, edits in grouped.items():
        opening = ('<chapter osisID="' + key + '">').encode()
        require(old.count(opening)==1, "Revision chapter anchor differs")
        start = old.index(opening)
        end = old.index(b"</chapter>",start)+len(b"</chapter>")
        raw = old[start:end]
        for record in edits:
            before, after = record["before"].encode(), record["after"].encode()
            require(raw.count(before)==1, "Revision operation anchor differs: "+record["id"])
            raw=raw.replace(before,after,1)
        restored=raw
        for record in reversed(edits):
            before, after=record["before"].encode(),record["after"].encode()
            require(restored.count(after)==1, "Non-reversible revision operation")
            restored=restored.replace(after,before,1)
        require(restored==old[start:end], "Non-reversible revision chapter")
        ranges.append((start,end,raw))
    for start,end,raw in sorted(ranges):
        require(cursor<=start<end, "Overlapping revision chapters")
        chunks.extend((old[cursor:start],raw))
        cursor=end
    chunks.append(old[cursor:])
    require(b"".join(chunks)==new, "Revision replay does not equal candidate")
    require(type(n["expected_verse_keys"]) is int and n["expected_verse_keys"]>0
            and n["actual_verse_keys"]==n["expected_verse_keys"]
            and n["missing_keys"]==n["extra_keys"]==n["native_adjacent_range_links_missing"]
                ==n["unparseable_unique_raw_bodies"]==0 and not n["failure_counts"]
            and SHA.fullmatch(n["native_raw_corpus_sha256"]), "Incomplete revision native corpus")
    for scope,total in (("section",n["sections"]),("intro",n["intro_and_outline_blocks"])):
        require(type(total) is int and total>=0 and (scope!="section" or total>0)
                and all(n["checks"][scope+"_"+kind+"_pass"]==total
                        for kind in ("text","reference","note")), "Incomplete revision native comparison")
    package, reader = rc["package"], rc["reader"]
    require(rc["status"]=="validated_unpublished_release_candidate" and run_url(rc["run_url"])
            and package["source_sha256"]==digest(new)
            and package["previous_source_sha256"]==digest(old)
            and package["validation_run"]==review["run_url"]
            and package["version"]==current and package["module_id"]==ident and package["sword_id"]==sid
            and reader["candidate_sha256"]==digest(new)
            and reader["source_build_real_gtk"] is True
            and type(reader["samples"]) is list and len(reader["samples"])>0
            and len({sample["reference"] for sample in reader["samples"]})==len(reader["samples"])
            and all(sample["gtk_buffer_nonempty"] is True and sample["gtk_section_matches_document"] is True
                    and SHA.fullmatch(sample["sha256"]) for sample in reader["samples"]),
            "Incomplete revision package or actual reader receipt")
    require(review["compiler"]["compiled"] is True, "Revision compiler evidence missing")
    compiled = {Path(m["path"]).name:m["sha256"] for m in review["compiler"]["members"]
                if not m["path"].startswith("mods.d/")}
    # Re-read the exact retained configuration rather than trusting a
    # caller-provided driver/version dictionary that can drift from payload.
    from validate import parse_conf
    conf_path=directory/"payload/mods.d"/(sid.lower()+".conf")
    actual_sid, actual_conf=parse_conf(conf_path)
    require(actual_sid==sid and actual_conf==conf, "Revision native metadata differs from retained configuration")
    actual=checked_zcom_payload_files(directory/"payload",sid,conf["BlockType"])
    require(set(actual)==set(package["payload_sha256"])==set(artifact["payload_sha256"])
            and len(compiled)==len(actual)-1
            and proof["schema_version"]==artifact["schema_version"]==1
            and proof["source_kind"]==plan["source_kind"]
            and proof["candidate_sha256"]==artifact["candidate_sha256"]==digest(new)
            and proof["source_approved_osis_sha256"]==digest(new)
            and proof["package_sha256"]==package["package_sha256"]
            and SHA.fullmatch(package["package_sha256"])
            and proof["package_size_bytes"]==package["package_size_bytes"]
            and type(package["package_size_bytes"]) is int and package["package_size_bytes"]>0
            and proof["native_raw_corpus_sha256"]==artifact["native_raw_corpus_sha256"]==n["native_raw_corpus_sha256"]
            and proof["validation_sha256"]==plan["validation"]["sha256"]
            and proof["package_receipt_sha256"]==artifact["package_receipt_sha256"]==plan["package_receipt"]["sha256"],
            "Revision payload or receipt binding differs")
    for name,path in actual.items():
        sha=digest(path.read_bytes())
        require(sha==artifact["payload_sha256"][name]==package["payload_sha256"][name]
                and (name.startswith("mods.d/") or compiled[Path(name).name]==sha),
                "Revision payload SHA256 differs: "+name)


def verify_editorial_revision_release(directory, root, metadata, conf, plan, proof, artifact):
    """Release authorization is deliberately separate from candidate validation."""
    auth=plan["authorization"]
    rights=metadata["rights"]
    def approval_url(value):
        return isinstance(value,str) and re.fullmatch(
            r"https://github\.com/[^/]+/[^/]+/(?:issues|pull)/[1-9][0-9]*(?:#issuecomment-[1-9][0-9]*)?",value)
    if (plan["status"]!="owner_authorized_for_release"
            or metadata["quality"]["status"]!="approved" or proof["status"]!="validated"
            or auth["approved_by"]!="Bible Resources project owner"
            or any(auth.get(k) is not True for k in ("editorial_approved","publication_approved","known_limitations_accepted"))
            or not approval_url(auth["evidence_url"])
            or proof["editorial_approval_url"]!=auth["evidence_url"]
            or plan["candidate"]["path"]!="sources/cleaned/commentaries/"+metadata["language"]+"/"+metadata["id"]+"/"+metadata["id"]+".osis.xml"):
        raise ValueError("Explicit revision editorial/publication authorization missing")
    if (rights.get("redistribution_allowed") is not True or rights.get("derivatives_allowed") is not True
            or rights["license"]!=conf.get("DistributionLicense")
            or rights["evidence_url"]!=auth["rights_evidence_url"]
            or not approval_url(auth["rights_evidence_url"])
            or set(plan["rights_components"])!={"previous_edition","authorial_witness","revision","secondary_material"}
            or any(v.get("cleared") is not True or not v.get("evidence_url","").startswith("https://")
                   for v in plan["rights_components"].values())):
        raise ValueError("Revision rights not cleared")
    verify_editorial_revision_candidate(directory,root,metadata,conf,plan,proof,artifact)


def reviewed_modern_commentary_errors(directory: Path, root: Path,
                                     metadata: dict, conf: dict) -> list[str]:
    prefix = f"{directory.name}: [MODERN_COMMENTARY_PROOF_INVALID] "
    try:
        def load(path: Path) -> dict:
            if (path.is_symlink() or not path.is_file()
                    or path.stat().st_size > 1_000_000):
                raise ValueError("Missing or unsafe source-evidence JSON")
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError("Source-evidence JSON must be an object")
            return value

        def sha(value: object) -> bool:
            return isinstance(value, str) and SHA.fullmatch(value) is not None

        ident = metadata["id"]
        if metadata.get("index_audit") != {
            "mode": "reviewed_modern_commentary_rebuild",
            "manifest": f"config/commentary-rebuilds/{ident}.json",
        }:
            raise ValueError("Missing source-bound modern commentary review route")
        plan = load(root / "config/commentary-rebuilds" / (ident + ".json"))
        proof = load(directory / "SOURCE_VALIDATION.json")
        artifact = load(directory / "RELEASE_ARTIFACT_PROOF.json")
        if plan.get("source_kind") == "reviewed_commentary_editorial_revision":
            verify_editorial_revision_release(directory, root, metadata, conf, plan, proof, artifact)
            return []
        if plan.get("source_kind") == "reviewed_commentary_translation":
            verify_translation_release(directory, root, metadata, conf, plan, proof, artifact)
            return []
        decisions = load(root / "sources/cleaned/commentaries/en/hmcc-modern/"
                         "editorial/evidence/OWNER_EDITORIAL_DECISIONS_2026-11-19.json")
        if (plan.get("schema_version") != 1
                or plan.get("status") != "owner_authorized_for_release"
                or plan.get("module_id") != ident
                or plan.get("sword_id") != metadata["sword_id"]
                or plan.get("version") != metadata["version"]
                or plan.get("source_module") != "MHCC 0.1.1"
                or plan.get("original_native_sha256") !=
                    decisions.get("source_native_corpus_sha256")
                or not sha(plan.get("source_approved_osis_sha256"))
                or plan.get("source_decisions") !=
                    "sources/cleaned/commentaries/en/hmcc-modern/editorial/evidence/OWNER_EDITORIAL_DECISIONS_2026-11-19.json"
                or plan.get("approved_link_cases") != 15
                or plan.get("approved_link_destinations") != 28
                or plan.get("historical_authorial_restorations") != 2
                or plan.get("release_id") != "HMCCModern"
                or metadata["quality"]["edition"] != "reader_optimized"):
            raise ValueError("Source/edition, counted corrections or release identity changed")
        links = decisions.get("link_cases")
        if (not isinstance(links, list) or len(links) != 15
                or sum(len(v["approved_derived_destinations"]) for v in links) != 28
                or len(decisions.get("ccel_only_sections", [])) != 2):
            raise ValueError("Owner-reviewed source decisions no longer match")
        auth = plan.get("authorization", {})
        if (auth.get("approved_by") != "Bible Resources project owner"
                or auth.get("approval_url") !=
                    "https://github.com/icfmp/Bible-Resources/pull/272"
                or not isinstance(auth.get("decision"), str)
                or len(auth["decision"]) < 50):
            raise ValueError("No edition-specific owner publication instruction")
        rights = metadata["rights"]
        if (rights.get("license") != conf.get("DistributionLicense")
                or not rights.get("redistribution_allowed")
                or not rights.get("derivatives_allowed")
                or plan.get("underlying_public_domain_source") !=
                    "CrossWire MHCC 2.0 — Public Domain / Copy Freely"
                or plan.get("derivative_rights_status") !=
                    "owner_authorized_distribution_no_relicensing_of_underlying_source"
                or conf.get("SourceType") != "OSIS"
                or conf.get("ModDrv") != "zCom"
                or conf.get("BlockType") != "CHAPTER"
                or conf.get("Versification") != "KJV"
                or conf.get("Encoding") != "UTF-8"
                or conf.get("Version") != metadata["version"]):
            raise ValueError("Edition-specific rights, format or native metadata mismatch")
        expected = {
            "status": "validated",
            "source_kind": "reviewed_modern_commentary_rebuild",
            "curated_module_id": metadata["sword_id"],
            "curated_version": metadata["version"],
            "original_native_sha256": plan["original_native_sha256"],
            "source_approved_osis_sha256": plan["source_approved_osis_sha256"],
            "source_reader_run_url": plan["source_reader_run_url"],
            "approved_link_cases": 15,
            "approved_link_destinations": 28,
            "historical_authorial_restorations": 2,
            "compiled_zcom_members_identical_to_accepted_QA": True,
            "original_source_unchanged": True,
            "modern_manuscripts_unchanged": True,
        }
        if proof.get("schema_version") != 1 or any(
                proof.get(k) != v for k, v in expected.items()):
            raise ValueError("Reviewed source-to-binary attestation differs")
        if (artifact.get("schema_version") != 1
                or artifact.get("source_artifact_id") !=
                    plan["source_artifact_id"]
                or artifact.get("source_run_id") != plan["source_run_id"]
                or artifact.get("source_archive_sha256") !=
                    plan["source_archive_sha256"]
                or artifact.get("source_archive_size_bytes") !=
                    plan["source_archive_size_bytes"]
                or artifact.get("source_approved_osis_sha256") !=
                    plan["source_approved_osis_sha256"]
                or not sha(artifact.get("source_archive_sha256"))
                or artifact.get("source_binary_data_identical") is not True):
            raise ValueError("Exact approved QA artifact not bound to final binary")
        expected_members = artifact.get("payload_sha256")
        folder = metadata["sword_id"].lower()
        members = zcom_payload_paths(metadata["sword_id"], conf["BlockType"])
        if not isinstance(expected_members, dict) or set(expected_members) != members:
            raise ValueError("Expected seven native zCom payload members missing")
        actual = checked_zcom_payload_files(
            directory / "payload", metadata["sword_id"], conf["BlockType"])
        for name in sorted(members):
            digest = expected_members[name]
            if not sha(digest) or hashlib.sha256(actual[name].read_bytes()).hexdigest() != digest:
                raise ValueError("Compiled member SHA256 differs: " + name)
        source_members = artifact.get("original_QA_six_data_member_sha256")
        if not isinstance(source_members, dict) or len(source_members) != 6:
            raise ValueError("Missing six independent source binary member hashes")
        for name in members - {"mods.d/" + folder + ".conf"}:
            if source_members.get(name) != expected_members[name]:
                raise ValueError("Modern approved source binary not preserved")
        if "header_revision" in plan:
            verify_header_only_revision(directory,root,metadata,plan,proof,artifact)
    except (KeyError, ValueError, TypeError, OSError, AttributeError) as exc:
        return [prefix + str(exc)]
    return []
