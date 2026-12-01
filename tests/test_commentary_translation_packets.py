import sys
from pathlib import Path
import unittest
import tempfile
import json
from types import SimpleNamespace
from hashlib import sha256

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from commentary_translation_packets import chapters, audit_text, signature, sync_body, assemble, check
from source_osis_inventory import _source_tree


class TranslationPacketsTest(unittest.TestCase):
    def test_chapter_container_and_milestones(self):
        root = _source_tree(b'<osis xmlns="http://www.bibletechnologies.net/2003/OSIS/namespace"><osisText><div type="chapter" osisID="Gen.1"><chapter osisID="Gen.1" sID="Gen.1"/><p>A <hi>B</hi> C.</p><chapter eID="Gen.1"/></div></osisText></osis>')
        chapter = chapters(root)["Gen.1"]
        self.assertIn("A B C.", audit_text(chapter))
        self.assertEqual(signature(chapter)[0], chapter.tag)

    def test_sync_preserves_release_gates_and_rejects_regression(self):
        body = "- [ ] release\n### Genesis\n- [ ] 1 — Translation\n- [ ] 1 — Editorial audit\n"
        progress = {"total_chapters": 1, "completed": [["Genesis", 1, "Translation"]]}
        updated = sync_body(body, progress)
        self.assertEqual(updated, body.replace("[ ] 1 — Translation", "[x] 1 — Translation"))
        with self.assertRaises(ValueError):
            sync_body(updated, {"total_chapters": 1, "completed": []})

    def test_audit_requires_translation(self):
        with self.assertRaises(ValueError):
            sync_body("", {"total_chapters": 1, "completed": [["Genesis", 1, "Editorial audit"]]})

    def test_assemble_requires_complete_coverage_and_preserves_template_header(self):
        source = b'<osis xmlns="http://www.bibletechnologies.net/2003/OSIS/namespace"><osisText xml:lang="en"><chapter osisID="Gen.1"><p>Hello.</p></chapter></osisText></osis>'
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            modern = root / "source.xml"
            modern.write_bytes(source)
            template = root / "template.xml"
            template.write_bytes(source.replace(b'xml:lang="en"', b'xml:lang="fr"'))
            fragments = root / "fragments"
            fragments.mkdir()
            output = root / "candidate.xml"
            args = SimpleNamespace(modern=modern, modern_sha=sha256(source).hexdigest(),
                                   template=template, language="fr",
                                   manuscripts=fragments, output=output)
            with self.assertRaises(ValueError):
                assemble(args)
            self.assertFalse(output.exists())
            (fragments / "Gen.1.xml").write_text('<chapter xmlns="http://www.bibletechnologies.net/2003/OSIS/namespace" osisID="Gen.1"><p>Bonjour.</p></chapter>')
            assemble(args)
            self.assertIn(b"Bonjour.", output.read_bytes())
            self.assertIn(b'xml:lang="fr"', output.read_bytes())
            with self.assertRaises(FileExistsError):
                assemble(args)

    def test_explicit_addition_keeps_strict_validation_and_assembly(self):
        ns = "http://www.bibletechnologies.net/2003/OSIS/namespace"
        source = (f'<osis xmlns="{ns}"><osisText xml:lang="en">'
                  '<chapter osisID="Gen.1"><p>Hello.</p></chapter></osisText></osis>').encode()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            modern = root / "source.xml"
            modern.write_bytes(source)
            template = root / "template.xml"
            template.write_bytes(source.replace(b'xml:lang="en"', b'xml:lang="fr"'))
            fragments = root / "fragments"
            fragments.mkdir()
            fragment = fragments / "Gen.1.xml"
            ledger = root / "ledger.json"
            output = root / "candidate.xml"
            added = '<div type="introduction"><p>Introduction.</p></div>'
            record = {"chapter": "Gen.1", "child_index": 0, "source_issue": 1,
                      "source_evidence": "Reviewed source omission", "added_xml": added}
            plan = {"schema_version": 1, "modern_sha256": sha256(source).hexdigest(),
                    "records": [record]}
            def save():
                ledger.write_text(json.dumps({"structural_restorations": plan}))
            save()
            def write(body):
                fragment.write_text(f'<chapter xmlns="{ns}" osisID="Gen.1">{body}</chapter>')
            args = SimpleNamespace(modern=modern, modern_sha=sha256(source).hexdigest(),
                                   template=template, language="fr", manuscripts=fragments,
                                   output=output, restorations=ledger)
            write(added + '<p>Bonjour.</p>')
            check(args)
            assemble(args)
            self.assertIn(b'Introduction.', output.read_bytes())
            self.assertIn(b'Bonjour.', output.read_bytes())
            args.restorations = None
            with self.assertRaises(ValueError):
                check(args)
            args.restorations = ledger
            for body in ('<p>Bonjour.</p>',
                         '<p>Bonjour.</p>' + added,
                         added.replace('Introduction.', 'Changed.') + '<p>Bonjour.</p>',
                         added + '<p type="changed">Bonjour.</p>',
                         added + '<p>Bonjour.</p><p>Extra.</p>',
                         added + 'Unexpected tail<p>Bonjour.</p>'):
                write(body)
                with self.assertRaises(ValueError):
                    check(args)
            write(added + '<p>Bonjour.</p>')
            for records in ([record, record], [{**record, "chapter": "Gen.2"}],
                            [{**record, "child_index": 99}],
                            [{**record, "added_xml": added + '<p>Extra.</p>'}]):
                plan["records"] = records
                save()
                with self.assertRaises(ValueError):
                    check(args)
            plan["records"] = [record]
            plan["modern_sha256"] = "0" * 64
            save()
            with self.assertRaises(ValueError):
                check(args)

    def test_exact_revisions_are_reversed_only_for_structural_validation(self):
        from commentary_translation_packets import git_blob_sha
        ns = "http://www.bibletechnologies.net/2003/OSIS/namespace"
        source = (f'<osis xmlns="{ns}"><osisText xml:lang="en">'
                  '<chapter osisID="Gen.1"><p>Text A. Text B.</p></chapter></osisText></osis>').encode()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            modern = root / "source.xml"
            modern.write_bytes(source)
            template = root / "template.xml"
            template.write_bytes(source.replace(b'xml:lang="en"', b'xml:lang="fr"'))
            fragments = root / "fragments"
            fragments.mkdir()
            fragment = fragments / "Gen.1.xml"
            first, second = root / "first.json", root / "second.json"
            ledger = root / "revisions.json"
            output = root / "candidate.xml"
            original = (f'<chapter xmlns="{ns}" osisID="Gen.1">'
                        '<p>Texte A. Texte B.</p></chapter>').encode()
            a = '<note type="x-editorial">Texte A.</note>'
            b = '<reference osisRef="Gen.1.1">Texte B.</reference>'
            intermediate = original.replace(b'Texte A.', a.encode())
            final = intermediate.replace(b'Texte B.', b.encode())
            def receipt(before, after, prior):
                return {"chapter": "Gen.1", "original_blob": git_blob_sha(prior),
                        "before": before, "after": after}
            r1 = receipt("Texte A.", a, original)
            r2 = receipt("Texte B.", b, intermediate)
            first.write_text(json.dumps({"changes": [r1]}))
            second.write_text(json.dumps({"receipts": [r2]}))
            manifest = {
                "schema_version": 1, "modern_sha256": sha256(source).hexdigest(),
                "stages": [
                    {"evidence_files": [{"path": "first.json", "records_key": "changes"}]},
                    {"evidence_files": [{"path": "second.json", "records_key": "receipts"}]},
                ],
            }
            def save_manifest():
                ledger.write_text(json.dumps(manifest))
            save_manifest()
            args = SimpleNamespace(modern=modern, modern_sha=sha256(source).hexdigest(),
                                   template=template, language="fr", manuscripts=fragments,
                                   output=output, revisions=ledger)
            fragment.write_bytes(final)
            check(args)
            assemble(args)
            self.assertIn(a.encode(), output.read_bytes())
            self.assertIn(b.encode(), output.read_bytes())
            args.revisions = None
            with self.assertRaises(ValueError):
                check(args)
            args.revisions = ledger
            for bad in (original, intermediate, final.replace(b'Texte B.', b'Changed.'),
                        final.replace(b'<p>', b'<p type="changed">'),
                        final.replace(a.encode(), a.encode() + a.encode())):
                fragment.write_bytes(bad)
                with self.assertRaises(ValueError):
                    check(args)
            fragment.write_bytes(final)
            for records in ([r1, r1], [{**r1, "original_blob": "0" * 40}],
                            [{**r1, "chapter": "Gen.2"}]):
                first.write_text(json.dumps({"changes": records}))
                with self.assertRaises(ValueError):
                    check(args)
            first.write_text(json.dumps({"changes": [r1]}))
            manifest["stages"].reverse()
            save_manifest()
            with self.assertRaises(ValueError):
                check(args)
            manifest["stages"].reverse()
            manifest["modern_sha256"] = "0" * 64
            save_manifest()
            with self.assertRaises(ValueError):
                check(args)

    def test_header_only_template_preserves_structure_and_rejects_outside_text(self):
        from commentary_translation_packets import template_from_header, xml
        ns = "http://www.bibletechnologies.net/2003/OSIS/namespace"
        source = (f'<osis xmlns="{ns}"><osisText osisIDWork="English" osisRefWork="Bible" '
                  'xml:lang="en" canonical="false"><header><work osisWork="English">'
                  '<title>Original</title></work></header><div type="book" osisID="Gen">'
                  '<chapter osisID="Gen.1"><p>Text.</p></chapter></div></osisText></osis>')
        header = (f'<osisText xmlns="{ns}" osisIDWork="French" osisRefWork="Bible" '
                  'xml:lang="fr" canonical="false"><header><work osisWork="French">'
                  '<title>Traduction</title></work></header></osisText>')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            modern = root / "source.xml"
            modern.write_text(source)
            target_header = root / "header.xml"
            target_header.write_text(header)
            fragments = root / "fragments"
            fragments.mkdir()
            fragment = fragments / "Gen.1.xml"
            fragment.write_text(f'<chapter xmlns="{ns}" osisID="Gen.1"><p>Texte.</p></chapter>')
            output = root / "candidate.xml"
            args = SimpleNamespace(modern=modern, modern_sha=sha256(source.encode()).hexdigest(),
                                   header=target_header, language="fr", manuscripts=fragments,
                                   output=output)
            original = _source_tree(source.encode())
            template = template_from_header(original, target_header, "fr")
            self.assertEqual(signature(chapters(template)["Gen.1"]), signature(chapters(original)["Gen.1"]))
            self.assertIn('osisIDWork="English"', xml(original))
            self.assertIn('osisIDWork="French"', xml(template))
            assemble(args)
            self.assertIn(b"Texte.", output.read_bytes())
            self.assertIn(b"Traduction", output.read_bytes())
            self.assertNotIn(b"Original", output.read_bytes())
            for wrong in (header.replace('canonical="false"', 'canonical="true"'),
                          header.replace('osisWork="French"', 'osisWork="Other"'),
                          header.replace('xml:lang="fr"', 'xml:lang="en"'),
                          header.replace('</osisText>', '<p>Unexpected</p></osisText>')):
                target_header.write_text(wrong)
                with self.assertRaises(ValueError):
                    template_from_header(original, target_header, "fr")
            target_header.write_text(header)
            for outside in (source.replace('<chapter osisID=', 'Outside<chapter osisID='),
                            source.replace('</chapter>', '</chapter>Outside'),
                            source.replace('</header>', '</header>Outside'),
                            source.replace('<chapter osisID=', '<title>Outside</title><chapter osisID=')):
                with self.assertRaises(ValueError):
                    template_from_header(_source_tree(outside.encode()), target_header, "fr")

