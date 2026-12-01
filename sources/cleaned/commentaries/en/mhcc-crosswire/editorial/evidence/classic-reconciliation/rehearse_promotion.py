"""Verify the exact candidate through the existing production contract, without publishing."""
import copy,hashlib,json,os,shutil
from pathlib import Path
from validate import validate,parse_conf
from build import build
from catalogue_release_coverage import coverage
from publish_reviewed_release import approved_release
from reviewed_compiled_commentary_rebuild import reviewed_rebuilt_commentary_errors
root=Path.cwd()
tmp=Path(os.environ["RUNNER_TEMP"])
edition=root/"sources/cleaned/commentaries/en/mhcc-crosswire"
staging=edition/"editorial/releases/1.1.0-candidate"
prev=edition/"editorial/evidence/release-1.0.0"
out=tmp/"classic-integration";out.mkdir()
def read(p):return json.loads(p.read_text())
def save(p,obj):p.write_text(json.dumps(obj,indent=2,sort_keys=True,ensure_ascii=False)+"\n")
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
ledger=read(staging/"SOURCE_LEDGER.json")
native=read(staging/"NATIVE_RECEIPT.json")
pkg=read(staging/"PACKAGE_RECEIPT.json")
brnp=read(staging/"BRNP.json")
assert not pkg["publication_approved"] and not ledger["publication_approved"]
assert brnp["sha256"]==pkg["source_sha256"] and brnp["official_osis"]["status"]=="validated" and brnp["finding_count"]==0
review=read(prev/"review-manifest.json")
meta=read(prev/"metadata.json")
audit=read(prev/"SOURCE_AUDIT.json")
proof=read(prev/"SOURCE_VALIDATION.json")
release=read(prev/"release-plan.json")
changes=sorted({k[1] for k in native["changed_keys"]})
ref_changes=sorted({k[1] for op in ledger["operations"] if op["kind"] in {"extend_visible_citation","replace_destination","split_visible_composite","visible_reference_erratum"} for k in native["operation_hosts"][op["id"]]})
assert len(changes)==398 and len(ledger["operations"])==59
evidence={"schema_version":1,"previous_source_sha256":ledger["previous_source_sha256"],"candidate_source_sha256":pkg["source_sha256"],"previous_native_corpus_sha256":native["previous_native_sha256"],"candidate_native_corpus_sha256":pkg["native_corpus_sha256"],"candidate_native_counts":native["native_counts"],"payload_sha256":pkg["payload_sha256"],"semantic_changed_keys":changes,"reference_changed_keys":ref_changes,"missing_keys":[],"extra_keys":[],"changed_alias_links":[],"parse_failures":0,"brnp_findings":brnp["finding_count"],"official_osis_schema_validated":True,"native_link_topology_equal":native["unchanged_native_link_topology"],"opaque_top_bytes_equal":native["opaque_top_bytes_equal"],"source_reversible":ledger["source_reversible"],"remaining_source_text_and_markup_equal":ledger["nonreference_structure_equal"] and ledger["only_declared_visible_text_delta"],"all_native_entries_compared":native["all_native_entries_compared"],"reader_checks_passed":all(s["actual_reader_pass"] for s in pkg["samples"]),"source_ledger_sha256":sha(staging/"SOURCE_LEDGER.json"),"native_receipt_sha256":sha(staging/"NATIVE_RECEIPT.json"),"package_receipt_sha256":sha(staging/"PACKAGE_RECEIPT.json"),"comparison_evidence_url":"https://github.com/icfmp/Bible-Resources/actions/runs/46693267095","reader_evidence_url":"https://github.com/icfmp/Bible-Resources/actions/runs/46696250665","limitations":"Actual diatheke plain/internal checks, not packaged Flatpak or manual GUI link clicks. No new historical printed witness certification. Exact source/native scoped comparison, not historical raw-byte parity."}
save(out/"incremental-native-reader.json",evidence)
revision={"previous_version":"1.0.0","previous_review_sha256":sha(prev/"review-manifest.json"),"previous_cleanup_sha256":sha(prev/"CLEANUP_MANIFEST.json"),"previous_metadata_sha256":sha(prev/"metadata.json"),"previous_validation_sha256":sha(prev/"SOURCE_VALIDATION.json"),"previous_native_corpus_sha256":native["previous_native_sha256"],"previous_source_sha256":ledger["previous_source_sha256"],"source_name":"mhcc.osis.xml","candidate_source_sha256":pkg["source_sha256"],"evidence_sha256":sha(out/"incremental-native-reader.json"),"source_ledger_sha256":evidence["source_ledger_sha256"],"semantic_changed_keys":changes,"reference_changed_keys":ref_changes}
review.pop("metadata_promotion",None)
review.update(version="1.1.0",status="validated_unpublished_release_candidate",candidate_native_corpus_sha256=pkg["native_corpus_sha256"],incremental_revision=revision,payload_sha256=pkg["payload_sha256"],authorization={"approved_by":"PENDING","scope":"Candidate validated, no publication authorized.","evidence_url":""})
audit.update(candidate_native_corpus_sha256=pkg["native_corpus_sha256"],incremental_revision=revision)
save(out/"SOURCE_AUDIT.json",audit)
review["source_audit_sha256"]=sha(out/"SOURCE_AUDIT.json")
proof.pop("metadata_promotion",None)
proof.update(status="validated_unpublished_candidate",curated_version="1.1.0",candidate_source_sha256=pkg["source_sha256"],candidate_native_corpus_sha256=pkg["native_corpus_sha256"],source_audit_sha256=review["source_audit_sha256"],incremental_evidence_sha256=revision["evidence_sha256"])
meta["version"]="1.1.0";meta["quality"]["status"]="candidate";meta["quality"]["reviewed_by"]="PENDING explicit owner publication authorization; exact candidate tested."
release.update(version="1.1.0",tag="mhcc-1.1.0",title="Matthew Henry's Concise Commentary — MHCC 1.1.0",zip_name="MHCC-1.1.0.zip",package_sha256=pkg["package_sha256"],package_size_bytes=pkg["package_size_bytes"],notes_path=str((edition/"editorial/releases/MHCC-1.1.0.md").relative_to(root)),authorization={"reviewed_by":"PENDING","decision":"No publication authorization","source_rights":"CrossWire Public Domain; exact recorded derivative candidate; no new secondary text adopted.","evidence_url":""})
cleanup=read(staging/"CLEANUP_MANIFEST.json");cleanup["reconstructed_source_size"]=(staging/"mhcc.osis.xml").stat().st_size
for name,obj in [("review-manifest-candidate.json",review),("SOURCE_VALIDATION-candidate.json",proof),("metadata-candidate.json",meta),("release-plan-candidate.json",release),("CLEANUP_MANIFEST-candidate.json",cleanup)]:save(out/name,obj)
notes="""# MHCC 1.1.0 — unpublished release candidate

59 exact reversible corrections from the prior French and Modern edition decisions. The original reconstructed classic 1.0.0 master and its release proofs are archived unchanged. All 28,742 native K addresses, 1,255 I entries, two opaque TOP entries, 24 historical aliases and adjacent entry-link topology are retained; 398 K entries changed exactly as reviewed. Official OSIS schema and BRNP structural subset: zero findings. Nine actual diatheke passage samples passed. Unresolved historical readings and unapproved secondary witness proposals remain documented; no new independent print certification, packaged Flatpak or manual GUI reference-click test is claimed.

This candidate is not publication authorization. Source and package receipts: runs 46693267095 and 46696250665. Prior review issues #608–#610.
"""
(out/"MHCC-1.1.0.md").write_text(notes)
# The workflow has no public-write permissions. The trial below is performed
# exclusively in a disposable checkout, with test-only approval inputs.
module=root/"modules/mhcc-crosswire"
canonical=edition/"mhcc.osis.xml"
shutil.copyfile(staging/"mhcc.osis.xml",canonical)
shutil.rmtree(module/"payload");shutil.copytree(staging/"payload",module/"payload")
evidence_dir=edition/"editorial/evidence/release-1.1.0";evidence_dir.mkdir()
for name in ("SOURCE_LEDGER.json","NATIVE_RECEIPT.json","PACKAGE_RECEIPT.json","BRNP.json"):shutil.copyfile(staging/name,evidence_dir/name)
shutil.copyfile(out/"incremental-native-reader.json",evidence_dir/"incremental-native-reader.json")
trial_url="https://github.com/example/test-only/issues/1"
review["status"]="owner_authorized_for_release"
review["authorization"]={"approved_by":"Bible Resources project owner","scope":"TEST ONLY disposable integration rehearsal, not actual authorization","evidence_url":trial_url}
proof["status"]="validated";meta["quality"].update(status="approved",reviewed_by="TEST ONLY disposable rehearsal")
release["authorization"]={"reviewed_by":"TEST ONLY","decision":"Disposable integration rehearsal, not actual authorization","source_rights":"Existing rights metadata unchanged for test only","evidence_url":trial_url}
cleanup.update(reconstructed_source_file=str(canonical.relative_to(root)),source_native_published_module="modules/mhcc-crosswire/payload",structural_normalization_evidence=str((evidence_dir/"SOURCE_LEDGER.json").relative_to(root)))
save(root/"config/commentary-rebuilds/mhcc-crosswire.json",review)
save(module/"SOURCE_AUDIT.json",audit);save(module/"SOURCE_VALIDATION.json",proof);save(module/"metadata.json",meta);save(edition/"CLEANUP_MANIFEST.json",cleanup)
(root/"config/release-plans/mhcc-1.0.0.json").unlink()
release_path=root/"config/release-plans/mhcc-1.1.0.json";save(release_path,release)
shutil.copyfile(out/"MHCC-1.1.0.md",root/release["notes_path"])
snapshot=root/"catalog/v1/catalog.json";cat=read(snapshot)
entry=next(m for m in cat["modules"] if m["id"]=="mhcc-crosswire")
entry["version"]="1.1.0";entry["download"].update(sha256=pkg["package_sha256"],size_bytes=pkg["package_size_bytes"])
save(snapshot,cat);save(out/"catalogue-entry-candidate.json",entry)
conf=parse_conf(module/"payload/mods.d/mhcc.conf")[1]
def check():return reviewed_rebuilt_commentary_errors(module,root,meta,conf)
assert not check(),check()
cases=[]
def tamper(path,needle):
    original=path.read_bytes()
    try:
        path.write_bytes(original+b" ")
        errors=check()
        assert errors and needle.lower() in str(errors).lower(),(str(path),errors)
        cases.append(str(path.relative_to(root)))
    finally:path.write_bytes(original)
tamper(prev/"mhcc.osis.xml","checksum")
tamper(evidence_dir/"SOURCE_LEDGER.json","checksum")
tamper(evidence_dir/"NATIVE_RECEIPT.json","checksum")
tamper(evidence_dir/"PACKAGE_RECEIPT.json","checksum")
tamper(module/"payload/modules/comments/zcom/mhcc/ot.czz","checksum")
# No publication flag may be inferred from a valid native payload.
review["status"]="validated_unpublished_release_candidate";save(root/"config/commentary-rebuilds/mhcc-crosswire.json",review)
assert check();cases.append("unapproved review")
review["status"]="owner_authorized_for_release";save(root/"config/commentary-rebuilds/mhcc-crosswire.json",review)
assert not check(),check()
mods,errors=validate(root);assert not errors,errors
dist=tmp/"classic-integration-dist";build(root=root,output=dist)
result=coverage(root,built=dist)
for file,_ in result["planned"]:approved_release(root,file,dist)
assert sha(dist/"sword/packages/MHCC.zip")==pkg["package_sha256"]
for name in ("hmcc-french","hmcc-modern"):
    item=next(m for m in cat["modules"] if m["id"]==name)
    assert sha(dist/"sword/packages"/(item["sword_id"]+".zip"))==item["download"]["sha256"]
receipt={"status":"success","synthetic_authorization_only_in_disposable_checkout":True,"publication_approved":False,"candidate_sha256":pkg["source_sha256"],"package_sha256":pkg["package_sha256"],"native_addresses_changed":len(changes),"reference_addresses_changed":len(ref_changes),"module_count":len(mods),"release_plans_verified":len(result["planned"]),"derivative_packages_unchanged":True,"negative_cases":cases,"run_id":os.environ["GITHUB_RUN_ID"],"commit":os.environ["GITHUB_SHA"]}
save(out/"INTEGRATION_REHEARSAL.json",receipt)
print("CLASSIC_INTEGRATION",json.dumps(receipt),flush=True)
