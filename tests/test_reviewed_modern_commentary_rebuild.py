"""Fail-closed regression tests for the distinct modern commentary source gate."""
from pathlib import Path
import json
import hashlib
import shutil
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from reviewed_modern_commentary_rebuild import reviewed_modern_commentary_errors
from validate import parse_conf


class ModernCommentaryReleaseContract(unittest.TestCase):
    def setUp(self):
        self.module = ROOT / "modules/hmcc-modern"
        self.metadata = json.loads((self.module / "metadata.json").read_text())
        self.conf = parse_conf(
            self.module / "payload/mods.d/hmccmodern.conf")[1]

    def test_owner_decision_evidence_is_edition_owned_and_complete(self):
        """Keep the four release evidence records with their canonical edition."""
        evidence = ROOT / "sources/cleaned/commentaries/en/hmcc-modern/editorial/evidence"
        required = (
            "OWNER_EDITORIAL_DECISIONS_2026-11-19.json",
            "ADDITIONAL_ORIGINAL_LINK_TARGET_ERRATA_2026-11-18.json",
            "FOUR_NATIVE_LINK_ERRATA_REVIEW_2026-11-18.json",
            "PRIMARY_SOURCE_STRICT_TWO_SECTION_QUARANTINE_2026-11-19.json",
        )
        for name in required:
            with self.subTest(name=name):
                path = evidence / name
                self.assertTrue(path.is_file())
                self.assertFalse(path.is_symlink())
                self.assertIsInstance(json.loads(path.read_text(encoding="utf-8")), dict)
        plan = json.loads(
            (ROOT / "config/commentary-rebuilds/hmcc-modern.json").read_text(
                encoding="utf-8"))
        self.assertEqual(
            plan["source_decisions"],
            "sources/cleaned/commentaries/en/hmcc-modern/editorial/evidence/"
            "OWNER_EDITORIAL_DECISIONS_2026-11-19.json")
        self.assertFalse((ROOT / "work").exists())

    def test_real_authenticated_binary_and_provenance_pass(self):
        self.assertEqual(
            reviewed_modern_commentary_errors(
                self.module, ROOT, self.metadata, self.conf), [])

    def test_a_modified_compressed_member_fails_even_if_other_metadata_is_true(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "hmcc-modern"
            shutil.copytree(self.module, target)
            member = target / "payload/modules/comments/zcom/hmccmodern/ot.czz"
            member.write_bytes(member.read_bytes() + b"\x00")
            failures = reviewed_modern_commentary_errors(
                target, ROOT, self.metadata, self.conf)
            self.assertTrue(failures)
            self.assertIn("SHA256 differs", failures[0])

    def test_extra_payload_member_fails_even_when_hashes_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "hmcc-modern"
            shutil.copytree(self.module, target)
            extra = target / "payload/modules/comments/zcom/hmccmodern/nt.unknown"
            extra.write_bytes(b"unreviewed bytes")
            failures = reviewed_modern_commentary_errors(
                target, ROOT, self.metadata, self.conf)
            self.assertTrue(failures)
            self.assertIn("inventory", failures[0].lower())

    def test_unapproved_module_path_and_driver_cannot_pass(self):
        revised = json.loads(json.dumps(self.metadata))
        revised["sword_id"] = "../escape"
        failures = reviewed_modern_commentary_errors(
            self.module, ROOT, revised, self.conf)
        self.assertTrue(failures)
        modified = dict(self.conf, BlockType="BOOK")
        failures = reviewed_modern_commentary_errors(
            self.module, ROOT, self.metadata, modified)
        self.assertTrue(failures)
        self.assertIn("metadata", failures[0].lower())

    def test_false_owner_authorization_fails(self):
        revised = json.loads(json.dumps(self.metadata))
        revised["rights"]["redistribution_allowed"] = False
        failures = reviewed_modern_commentary_errors(
            self.module, ROOT, revised, self.conf)
        self.assertTrue(failures)
        self.assertIn("rights", failures[0].lower())

    def test_a_different_sword_configuration_fails(self):
        modified = dict(self.conf)
        modified["Version"] = "0.2.0"
        failures = reviewed_modern_commentary_errors(
            self.module, ROOT, self.metadata, modified)
        self.assertTrue(failures)
        self.assertIn("metadata", failures[0].lower())



class TranslationCommentaryReleaseContract(unittest.TestCase):
    """Synthetic evidence tests only: cannot certify a real translation."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.module = self.root / "modules/test-translation"
        self.module.mkdir(parents=True)
        self.sid = "TestTranslation"
        self.issue = "https://github.com/example/project/issues/1"
        self.run = "https://github.com/example/project/actions/runs/1"
        self.edition = "sources/cleaned/commentaries/fr/test-translation/"
        self.conf = {"Version":"1.0.0","Lang":"fr","Versification":"KJV","ModDrv":"zCom",
                     "CompressType":"ZIP","BlockType":"CHAPTER","SourceType":"OSIS",
                     "Encoding":"UTF-8","DataPath":"./modules/comments/zcom/testtranslation/",
                     "DistributionLicense":"Permission to distribute"}
        self.metadata = {"id":"test-translation","sword_id":self.sid,"language":"fr",
                         "version":"1.0.0","category":"commentary","versification":"KJV",
                         "quality":{"status":"approved","edition":"reader_optimized"},
                         "rights":{"redistribution_allowed":True,"derivatives_allowed":True,
                                   "license":self.conf["DistributionLicense"],"evidence_url":self.issue},
                         "index_audit":{"mode":"reviewed_modern_commentary_rebuild",
                                       "manifest":"config/commentary-rebuilds/test-translation.json"}}
        def put(name, data):
            path = self.root / name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(data)
            return {"path":name,"sha256":hashlib.sha256(data).hexdigest()}
        self.put = put
        self.sources = {role: dict(put("sources/cleaned/commentaries/en/"+role+".xml",
                                            role.encode()),language="en",edition=role)
                        for role in ("drafting_source","authorial_witness")}
        self.candidate = put(self.edition+"test-translation.osis.xml",b"candidate")
        from reviewed_compiled_commentary_rebuild import zcom_payload_paths
        self.members = {}
        for name in zcom_payload_paths(self.sid,"CHAPTER"):
            data = name.encode()
            spec = put("modules/test-translation/payload/"+name,data)
            self.members[name] = spec["sha256"]
        self.digest = "a"*64
        self.native = {"source_candidate":{"sha256":self.candidate["sha256"]},
                       "osis":{"sha256":self.candidate["sha256"],"chapter_count":2,"chapter_content_readback_matches":2},
                       "schema":{"official_xsd_valid":True,"error_count":0},
                       "run":{"conclusion":"success","url":self.run},
                       "native":{"expected_verse_keys":2,"actual_verse_keys":2,"missing_keys":0,"extra_keys":0,
                                 "unparseable_unique_raw_bodies":0,"native_adjacent_range_links_missing":0,
                                 "failure_counts":{},"native_raw_corpus_sha256":self.digest,"sections":2,
                                 "intro_and_outline_blocks":1,
                                 "checks":{scope+"_"+kind+"_pass":total for scope,total in (("section",2),("intro",1))
                                           for kind in ("text","reference","note")}},
                       "compiler":{"driver":"zCom","versification":"KJV","module_id":self.sid,
                                   "direct_source_compilation":True,"compiler_projection_changed":False,
                                   "members":[{"path":p,"sha256":h} for p,h in self.members.items()]}}
        native = self.write_json(self.edition+"editorial/native.json",self.native)
        reader = self.write_json(self.edition+"editorial/reader.json",{
            "run_url":self.run,"conclusion":"success","native_raw_corpus_sha256":self.digest,
            "candidate_sha256":self.candidate["sha256"],"samples_passed":2,"samples_expected":2})
        self.plan = {"schema_version":1,"source_kind":"reviewed_commentary_translation",
                     "status":"owner_authorized_for_release","module_id":self.metadata["id"],
                     "sword_id":self.sid,"version":"1.0.0","language":"fr","sources":self.sources,
                     "candidate":self.candidate,"native_evidence":native,
                     "authorization":{"approved_by":"Bible Resources project owner","evidence_url":self.issue,
                                      "rights_evidence_url":self.issue,"editorial_approved":True,
                                      "publication_approved":True,"known_limitations_accepted":True},
                     "rights_components":{k:{"cleared":True,"evidence_url":self.issue} for k in
                                          ("drafting_source","authorial_witness","translation","secondary_material")}}
        self.proof = {"schema_version":1,"status":"validated","source_kind":self.plan["source_kind"],
                      "candidate_sha256":self.candidate["sha256"],"native_evidence_sha256":native["sha256"],
                      "native_raw_corpus_sha256":self.digest,"source_inputs":self.sources,
                      "editorial_review":{"chapters_reviewed":2,"owner_accepted":True,"evidence_url":self.issue},
                      "reader":{"receipt":reader}}
        self.artifact = {"schema_version":1,"candidate_sha256":self.candidate["sha256"],
                         "native_evidence_sha256":native["sha256"],"native_raw_corpus_sha256":self.digest,
                         "payload_sha256":self.members}

    def write_json(self, path, value):
        return self.put(path,json.dumps(value).encode())

    def check(self):
        self.write_json(self.metadata["index_audit"]["manifest"],self.plan)
        self.write_json("modules/test-translation/SOURCE_VALIDATION.json",self.proof)
        self.write_json("modules/test-translation/RELEASE_ARTIFACT_PROOF.json",self.artifact)
        return reviewed_modern_commentary_errors(self.module,self.root,self.metadata,self.conf)

    def test_generic_complete_binding_passes(self):
        self.assertEqual(self.check(),[])

    def test_no_owner_permission_fails(self):
        self.plan["authorization"]["publication_approved"] = False
        self.assertIn("authorization",self.check()[0])

    def test_unresolved_secondary_rights_fail(self):
        self.plan["rights_components"]["secondary_material"]["cleared"] = False
        self.assertIn("rights",self.check()[0])

    def test_modified_source_fails(self):
        (self.root/self.sources["authorial_witness"]["path"]).write_bytes(b"changed")
        self.assertIn("SHA256",self.check()[0])

    def test_modified_native_payload_fails(self):
        member = next(p for p in self.members if p.endswith(".czz"))
        (self.module/"payload"/member).write_bytes(b"changed")
        self.assertIn("SHA256",self.check()[0])

    def test_failed_reader_receipt_fails_even_with_new_digest(self):
        self.proof["reader"]["receipt"] = self.write_json(self.edition+"editorial/reader.json",{
            "run_url":self.run,"conclusion":"success","native_raw_corpus_sha256":self.digest,
            "candidate_sha256":self.candidate["sha256"],"samples_passed":1,"samples_expected":2})
        self.assertIn("reader receipt",self.check()[0])



class EditorialRevisionReleaseContract(unittest.TestCase):
    """Synthetic fixtures test the contract; no real release authorization."""
    def setUp(self):
        import copy
        self.copy=copy.deepcopy
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.ident="sample-revision"
        self.sid="SampleRevision"
        self.edition="sources/cleaned/commentaries/en/"+self.ident+"/"
        self.archive=self.edition+"editorial/releases/1.0.0/"
        self.module=self.root/"modules"/self.ident
        self.issue="https://github.com/example/test-only/issues/1"
        self.run="https://github.com/example/test-only/actions/runs/1"
        self.meta={"id":self.ident,"sword_id":self.sid,"language":"en","version":"1.1.0",
                   "category":"commentary","versification":"KJV",
                   "quality":{"status":"approved","edition":"reader_optimized"},
                   "rights":{"redistribution_allowed":True,"derivatives_allowed":True,
                             "license":"Test only","evidence_url":self.issue},
                   "index_audit":{"mode":"reviewed_modern_commentary_rebuild",
                                  "manifest":"config/commentary-rebuilds/"+self.ident+".json"}}
        self.conf={"Version":"1.1.0","Lang":"en","Versification":"KJV","ModDrv":"zCom",
                   "CompressType":"ZIP","BlockType":"CHAPTER","SourceType":"OSIS","Encoding":"UTF-8",
                   "DataPath":"./modules/comments/zcom/"+self.sid.lower()+"/",
                   "DistributionLicense":"Test only"}
        old=b'<osis xmlns="http://www.bibletechnologies.net/2003/OSIS/namespace"><osisText><chapter osisID="Gen.1"><p>Old wording.</p><p>Editor context.</p></chapter></osisText></osis>'
        new=old.replace(b"Old wording.",b"Restored wording.").replace(b"<p>Editor context.</p>",b'<p><note type="x-editorial">Editor context.</note></p>')
        old_spec=dict(self.put(self.archive+self.ident+".osis.xml",old),language="en",edition="Sample 1.0.0")
        new_spec=dict(self.put(self.edition+self.ident+".osis.xml",new),language="en",edition="Sample 1.1.0")
        witness=dict(self.put("sources/cleaned/commentaries/en/sample-witness/witness.osis.xml",old.replace(b"Old wording.",b"Restored wording.")),language="en",edition="Test witness")
        old_conf=self.put(self.archive+"module.conf",b"old config")
        old_meta=self.copy(self.meta);old_meta["version"]="1.0.0"
        old_identity={"module_id":self.ident,"sword_id":self.sid,"version":"1.0.0"}
        previous={"configuration":old_conf,
                  "metadata":self.j(self.archive+"metadata.json",old_meta),
                  "review_manifest":self.j(self.archive+"review.json",dict(old_identity,status="owner_authorized_for_release",source_approved_osis_sha256=old_spec["sha256"])),
                  "source_validation":self.j(self.archive+"source.json",{"status":"validated","candidate_sha256":old_spec["sha256"]}),
                  "artifact_proof":self.j(self.archive+"artifact.json",{"payload_sha256":{"mods.d/"+self.sid.lower()+".conf":old_conf["sha256"]}}),
                  "release_plan":self.j(self.archive+"release.json",dict(old_identity,package_sha256="b"*64))}
        base={"schema_version":1,"modern_sha256":old_spec["sha256"]}
        records=[dict(base,classic_sha256=witness["sha256"],records=[
                    {"id":"R1","chapter":"Gen.1","before":"Old wording.","after":"Restored wording.","classic_evidence":["Restored wording."]}]),
                 dict(base,records=[{"id":"A1","chapter":"Gen.1","before":"<p>Editor context.</p>","after":'<p><note type="x-editorial">Editor context.</note></p>'}])]
        ledgers=[dict(self.j(self.edition+"editorial/"+kind+".json",data),kind=kind) for kind,data in zip(("source","annotation"),records)]
        from reviewed_compiled_commentary_rebuild import zcom_payload_paths
        hashes={}
        for name in zcom_payload_paths(self.sid,"CHAPTER"):
            data=("["+self.sid+"]\n"+"\n".join(k+"="+v for k,v in self.conf.items())+"\n").encode() if name.startswith("mods.d/") else name.encode()
            hashes[name]=self.put("modules/"+self.ident+"/payload/"+name,data)["sha256"]
        self.raw_digest="a"*64
        validation={"status":"success","run_url":self.run,"brnp_findings":0,
                    "candidate":{"source_sha256":old_spec["sha256"],"classic_sha256":witness["sha256"],
                                 "candidate_sha256":new_spec["sha256"],"chapters":1,"changed_chapters":1,
                                 "edits":1,"editorial_annotations":1,"exact_reversible_anchors":True,
                                 "unchanged_scopes_and_inherited_notes":True},
                    "native":{"expected_verse_keys":1,"actual_verse_keys":1,"missing_keys":0,"extra_keys":0,
                              "native_adjacent_range_links_missing":0,"unparseable_unique_raw_bodies":0,
                              "failure_counts":{},"native_raw_corpus_sha256":self.raw_digest,"sections":1,"intro_and_outline_blocks":0,
                              "checks":{scope+"_"+kind+"_pass":total for scope,total in (("section",1),("intro",0)) for kind in ("text","reference","note")}},
                    "compiler":{"compiled":True,"members":[{"path":p,"sha256":v} for p,v in hashes.items()]}}
        rc={"status":"validated_unpublished_release_candidate","run_url":self.run,
            "package":{"source_sha256":new_spec["sha256"],"previous_source_sha256":old_spec["sha256"],
                       "validation_run":self.run,"version":"1.1.0","module_id":self.ident,"sword_id":self.sid,
                       "payload_sha256":hashes,"package_sha256":"c"*64,"package_size_bytes":123},
            "reader":{"candidate_sha256":new_spec["sha256"],"source_build_real_gtk":True,
                      "samples":[{"reference":"Gen.1.1","sha256":"d"*64,"gtk_buffer_nonempty":True,"gtk_section_matches_document":True}]}}
        self.plan={"schema_version":1,"status":"owner_authorized_for_release","source_kind":"reviewed_commentary_editorial_revision",
                   "module_id":self.ident,"sword_id":self.sid,"language":"en","version":"1.1.0","previous_version":"1.0.0",
                   "previous_source":old_spec,"candidate":new_spec,"authorial_witness":witness,"previous_release":previous,
                   "source_approved_osis_sha256":new_spec["sha256"],
                   "validation":self.j(self.edition+"editorial/validation.json",validation),
                   "package_receipt":self.j(self.edition+"editorial/package.json",rc),"ledgers":ledgers,
                   "authorization":{"approved_by":"Bible Resources project owner","editorial_approved":True,
                                    "publication_approved":True,"known_limitations_accepted":True,
                                    "evidence_url":self.issue,"rights_evidence_url":self.issue},
                   "rights_components":{k:{"cleared":True,"evidence_url":self.issue} for k in ("previous_edition","authorial_witness","revision","secondary_material")}}
        self.proof={"schema_version":1,"status":"validated","source_kind":self.plan["source_kind"],
                    "candidate_sha256":new_spec["sha256"],"source_approved_osis_sha256":new_spec["sha256"],
                    "previous_release":self.copy(previous),"native_raw_corpus_sha256":self.raw_digest,
                    "validation_sha256":self.plan["validation"]["sha256"],"package_receipt_sha256":self.plan["package_receipt"]["sha256"],
                    "package_sha256":"c"*64,"package_size_bytes":123,"editorial_approval_url":self.issue}
        self.artifact={"schema_version":1,"candidate_sha256":new_spec["sha256"],"native_raw_corpus_sha256":self.raw_digest,
                       "package_receipt_sha256":self.plan["package_receipt"]["sha256"],"payload_sha256":hashes}

    def put(self,name,raw):
        path=self.root/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        return {"path":name,"sha256":hashlib.sha256(raw).hexdigest()}

    def j(self,name,value):
        return self.put(name,json.dumps(value).encode())

    def check(self):
        self.j(self.meta["index_audit"]["manifest"],self.plan)
        self.j("modules/"+self.ident+"/SOURCE_VALIDATION.json",self.proof)
        self.j("modules/"+self.ident+"/RELEASE_ARTIFACT_PROOF.json",self.artifact)
        return reviewed_modern_commentary_errors(self.module,self.root,self.meta,self.conf)

    def test_exact_revision_and_explicit_authorization(self):
        self.assertEqual(self.check(),[])

    def test_no_publication_approval(self):
        self.plan["authorization"]["publication_approved"]=False
        self.assertIn("authorization",self.check()[0])

    def test_missing_rights(self):
        self.plan["rights_components"]["secondary_material"]["cleared"]=False
        self.assertIn("rights",self.check()[0])

    def test_altered_archive(self):
        (self.root/self.plan["previous_release"]["review_manifest"]["path"]).write_bytes(b"tampered")
        self.assertIn("SHA256",self.check()[0])

    def test_missing_edit(self):
        self.plan["ledgers"].pop()
        self.assertIn("inventory",self.check()[0])

    def test_duplicate_edit(self):
        self.plan["ledgers"].insert(0,self.plan["ledgers"][0])
        self.assertIn("operation",self.check()[0])

    def test_unbound_native_proof(self):
        self.proof["native_raw_corpus_sha256"]="0"*64
        self.assertIn("binding",self.check()[0])

    def test_modified_binary(self):
        member=next((self.module/"payload").rglob("*.czz"))
        member.write_bytes(b"tampered")
        self.assertIn("SHA256",self.check()[0])


if __name__ == "__main__":
    unittest.main()
