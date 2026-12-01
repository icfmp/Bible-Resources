# Bounded French commentary production — issue #587

**Completed translation case study, not the current generic procedure.** For the next language or larger commentary use the [maintained translation workflow](../../../../../../docs/workflows/COMMENTARY_TRANSLATION_FROM_CLEAN_SOURCE.md). Historical starting positions and initial test states below describe the initial setup only; the final receipts and release status are in the edition-local records and issue #587.

The source and review policy in [TRANSLATION_HANDOFF.json](TRANSLATION_HANDOFF.json) remains binding. Existing manuscripts are unchanged. Use `progress.json` as the compact task ledger; update it only after saving the matching manuscript and completing the relevant editorial pass. The issue is a human-facing mirror, not input for the language model.

## Connector-accessible cache (no local execution required)

The [generated chapter cache](https://github.com/icfmp/Bible-Resources/tree/work/hmcc-english-chapter-packets/sources/cleaned/commentaries/fr/hmcc-french/editorial/packets) is pinned at commit `354b145094512d69ec5649a39338a9989cd5fe0e`. It contains all 1,189 paired chapters, grouped in blocks of up to ten in JSON Lines files. Each record contains `chapter`, `modern_osis` and `classic_reading`. The index maps each chapter to its file and line. For chapter n, the filename starts at 1, 11, 21, etc. and uses a three-digit chapter number; line number is 1–10 within that book block.

For the next chapter, fetch `packets/Gen.011.jsonl`, line 6 only, from the cache branch. Fetch a range of lines for a bounded batch. Read only the selected records, not the full index or issue. Use exact classic source when the plain-text projection leaves ambiguity. The cache is generated, read-only, and must never be merged into the production branch. Modern fragments are source substrings with the standalone OSIS namespace added; classic readings retain ordered text and reference destinations but are not structural witnesses. The cache was generated through GitHub connector operations from the pinned blobs; its projection is not claimed to be byte-identical to the Python extractor's output.

Verified on both complete frozen blobs: balanced element boundaries, exact source substring roundtrip, 1,189 chapter containers each, identical chapter IDs and order. Verified after commit: 1,189 index entries and bounded retrieval of Gen.16 (8,111 characters). These are extraction checks, not editorial certification. At that initial checkpoint Python tests and final native assembly were unexecuted; both were subsequently completed. See the final edition-local validation receipts.

## Local reproducible extractor

Run from the repository root (the output directory must not yet exist):

```sh
python scripts/commentary_translation_packets.py extract \
  --modern sources/cleaned/commentaries/en/hmcc-modern/editorial/releases/1.0.0/hmcc-modern.osis.xml \
  --modern-sha 784dadcb4800c7e8d0fede02aa6116ee55d4f835b25168c4b3ba3ff530e1fb38 \
  --classic sources/cleaned/commentaries/en/mhcc-crosswire/editorial/evidence/release-1.0.0/mhcc.osis.xml \
  --classic-sha 6e692fe887b0952bda540599b99c2c39d4b71a9f3d8e32a443db405bf53da52e \
  --output /tmp/hmcc-translation-packets
```

Read only the requested chapter packets. Modern OSIS fragments retain structure and all inline markup; the classic reading projection strips technical wrappers but preserves text order, passage labels and reference destinations. For uncertain cases consult the actual frozen classic XML. The generated manifest identifies non-chapter text; never silently drop it. Generated packets are disposable, reproducible projections, not a second authoritative master.

Translate directly into existing OSIS chapter fragments (no lossy Markdown roundtrip). Use the existing manuscript naming convention and keep all tags, attributes, section boundaries and references. Use the modern source for translation and the classic witness for a separate meaning audit. Do not read the entire issue, prior manuscripts or sources into the model context. Resume at the current ledger; the historical starting point was Gen.16. Use actual complete cohorts, increasing size only when editorial quality and measured context budget permit.

`python scripts/commentary_translation_packets.py check --modern <source> --modern-sha <sha> --manuscripts <directory>` compares native fragment structures; semantic audit and release checks remain separate. The `assemble` subcommand builds a separate, complete editorial OSIS candidate from native fragments. It requires the pinned modern source, an explicitly reviewed target-language OSIS template (including header and all non-chapter content), and all chapter manuscripts. It rejects missing or extra chapters, structure drift and overwriting an existing output. Example: `python scripts/commentary_translation_packets.py assemble --modern <source> --modern-sha <sha> --manuscripts <directory> --template <reviewed-target-template> --language fr --output <new-candidate.osis.xml>`. Target header/metadata and non-chapter editorial decisions remain release-stage obligations; assembly is not editorial or publication approval.

At the end of a batch commit manuscripts and compact ledger. Synchronize the issue without displaying its body:

```sh
python scripts/commentary_translation_packets.py sync --progress sources/cleaned/commentaries/fr/hmcc-french/editorial/progress.json
python scripts/commentary_translation_packets.py sync --progress sources/cleaned/commentaries/fr/hmcc-french/editorial/progress.json --apply
```

The default is dry-run. The command requires authenticated GitHub CLI; it refuses checklist regressions and inventory mismatches. Do not run concurrent issue editors. The connector equivalent can fetch and transform the issue body within one tool execution and emit only counts. Never paste the complete body into the chat. The narrative checkpoint in the issue should be maintained separately or replaced by a link to the current ledger; release gates remain manual.

Initial ledger reconciled against the 15 already checked manuscript files and issue tasks. No change to published sources or French manuscript contents. Tool tests and registry regeneration are required before merging the branch.

## Explicit additive source reconciliation

Default `check` and `assemble` continue to enforce exact modern chapter structure. For a reviewed source omission, pass `--restorations <editorial-ledger.json>` to both commands. The ledger contains `structural_restorations` (schema version 1, modern SHA-256, records containing chapter ID, zero-based final child index, exact added OSIS XML in `added_xml`, source issue number and source evidence). The checker verifies the exact added subtree including text and attributes, rejects missing/duplicate/misplaced additions and unexpected structural differences, and compares the remainder to the unchanged pinned source. The assembly template retains the original modern chapter structure; the validated manuscripts carry the additions. This is not a semantic or source-witness audit, nor does the option grant editorial approval. All declared restored chapters must be present in a check invocation. A revised restoration requires revising the explicit editorial evidence. Full corpus and Python regression execution remain required before release.

## Bounded final editorial review (context budget)

The full `FINAL_REVIEW.json` is approximately 502 kB and the issue checklist approximately 63 kB. The two frozen English masters exceed 12 MB together. Never emit any of these entire files, full commit diffs, full recursive trees, or full cohort histories into the model context. Process them inside a tool call and return only explicit scalar counts, IDs, outstanding records and narrowly scoped text. A slice of an array of cohort objects is not safe: each object contains a complete chapter list. Project nested fields explicitly. Keep ordinary tool output below 10,000 characters, except deliberately selected source/target text needed for editorial comparison; size editorial batches by actual text volume, not merely by book count. Do not repeat previously verified source integrity work merely to restart a session.

For the remaining book introductions, use the generated read-only [paired introduction cache](https://github.com/icfmp/Bible-Resources/blob/2558295b5c0a166ee7c6352dcb9ba03121e04fac/sources/cleaned/commentaries/fr/hmcc-french/editorial/packets/book-introductions.jsonl), pinned at `2558295b5c0a166ee7c6352dcb9ba03121e04fac`, on the existing cache branch (do not merge it into the production branch). It contains one JSONL record per canonical book, in order (66 lines): 56 modern/classic pairs, eight classic-only introductions already restored, and two books without a separate introduction. Each record includes the exact modern introduction subtree and exact classic milestone span (or null); the selection handles both book-title and chapter-opening anchored classic introductions. The status field describes the initial cache classification, not live editorial progress. The connector extraction was checked for matched book inventories, closed classic milestone spans, nonempty classic text, 56 modern and 64 classic introductions, and readback of all 66 records. It is not parser/XSD validation or an independent semantic audit.

Read selected JSONL lines using `fetch_file` with `start_line` and `end_line`, or filter in the tool before emitting. Retrieve only the corresponding French introduction subtree from its first-chapter manuscript, not the whole chapter. Compare actual French wording against classic authority and the modern witness; record only targeted corrections and exact reviewed IDs. Preserve the existing structural restoration evidence. Keep the eight already reviewed introductions distinct from newly reviewed ones. Do not rewrite any manuscript with no editorial changes. Update the existing final review ledger programmatically, retaining all prior records; summarize progress with counts and next IDs only. Commit one completed cohort (or explicitly labeled partial checkpoint) and record the next action on #587. For the residual divergence queue, similarly project only unresolved entries; never replay the entire second-pass review. Technical tests and independent audit remain separate gates.

## Residual reconciliation navigation

Use `RECONCILIATION_QUEUE.json` as the compact navigation index for explicitly recorded residual chapter cases. The full `FINAL_REVIEW.json` remains the historical evidence ledger; the queue supplements it and is not an exhaustive occurrence inventory or independent certification. Read only the next actionable IDs and scoped locators, not completed records. Retrieve pinned chapter packet records and corresponding French manuscripts inside the connector execution layer; project exact affected passages and nearby context, matching section anchors and checking paragraph alignment before comparing. If a locator does not match uniquely, expand the relevant section rather than guessing. Mark already satisfactory contextual readings, blocked historical-witness cases, and deferred structural/occurrence inventory separately. Keep both pinned English masters unchanged. For corrections, verify unique replacement anchors, preserve ordered markup and reference identities, and verify committed readback. Record the correction receipt and next pending case. Initial bounded review covered 20 chapter cases (one manuscript changed); this is not 20 independently certified repairs. See issue #587 for protocol and checkpoints.

## Exact reviewed revision receipts

Use `--revisions <editorial/STRUCTURAL_REVISIONS.json>` alongside `--restorations <editorial/FINAL_REVIEW.json>` in both `check` and `assemble`. The source-pinned manifest references the existing 46 annotation and 8 reference-link receipts in chronological order. Each stage is reversed on an in-memory copy, requiring a unique exact anchor and matching the complete recorded pre-stage Git blob. The normal strict source structure and additive-restoration checks run on the projection; the original revised XML is parsed and retained in assembly. Any changed or stale receipt, unexpected extra edit, missing manuscript, duplicate or wrong-stage receipt is rejected. Future approved changes require updated exact evidence. This mechanism neither approves the edits nor waives official OSIS schema, complete coverage, native readback or independent editorial review. The branch has not yet passed the full regression or corpus runs.

## CCMH OSIS editorial candidate

The owner chose **Commentaire Concis de Matthew Henry**, short name **CCMH**. Use `CCMH` as the distinct OSIS work and prospective SWORD module ID; retain the internal resource slug `hmcc-french` and existing manuscript paths. `CCMH_HEADER.xml` is the explicit target work metadata; it is not release approval. The pinned Modern master has no non-header body text outside the 1,189 chapter containers. The generic `assemble --header` alternative rejects any nonblank outside-chapter text and unexpected target attribute changes; it retains all source body structure, checks the exact manuscript inventory and revisions, and writes a new candidate only. If any non-chapter body text exists in another source, supply a separately reviewed full `--template` instead.

From the repository root:

```sh
E=sources/cleaned/commentaries/fr/hmcc-french/editorial
M=sources/cleaned/commentaries/en/hmcc-modern/editorial/releases/1.0.0/hmcc-modern.osis.xml
S=784dadcb4800c7e8d0fede02aa6116ee55d4f835b25168c4b3ba3ff530e1fb38
python -m unittest discover -s tests -p test_commentary_translation_packets.py -v
python scripts/commentary_translation_packets.py check --modern "$M" --modern-sha "$S" --manuscripts "$E/manuscripts" --restorations "$E/FINAL_REVIEW.json" --revisions "$E/STRUCTURAL_REVISIONS.json"
python scripts/commentary_translation_packets.py assemble --modern "$M" --modern-sha "$S" --manuscripts "$E/manuscripts" --restorations "$E/FINAL_REVIEW.json" --revisions "$E/STRUCTURAL_REVISIONS.json" --header "$E/CCMH_HEADER.xml" --language fr --output /tmp/ccmh-candidate.osis.xml
```

Full runtime, official OSIS XSD, compiler projection, native and reader checks remain separate. Do not copy the candidate into a published module or catalogue until rights and editorial/release gates are explicitly satisfied.

### Reproducible candidate checkpoint

`CCMH_CANDIDATE.osis.xml` is retained as a working file, not a released module. Both CI runs ([first validation](https://github.com/icfmp/Bible-Resources/actions/runs/46537088457), [repeat and retention](https://github.com/icfmp/Bible-Resources/actions/runs/46537268839)) reconstructed the same 6,451,443-byte XML (SHA-256 `221dd18ac43f8c5133b6a0c8ec01a964f5f2b3c02e293f0ac85854ff52cb9065`), matched the content of all 1,189 chapter manuscripts exactly, and passed the pinned official OSIS XSD with zero errors. Seven unit tests, eight structural restorations and 54 exact revision receipts passed. The candidate contains 4,049 commentary sections, 1,217 reference elements and 73 notes. Retention commit `2b6c165352c9b26acba1d271a5fb6780a0604b80`, Git blob `1c935090fc1a6a61077d6aba1e2aa60c57aa365d`. The workflow is read-only again. Compiler projection, native and reader checks, registry regeneration, independent review and editorial/rights/release gates remain open.

## CCMH private SWORD compilation checkpoint

The exact retained OSIS was compiled without any source transformation by stock `osis2mod -z z -b 3` in a disposable isolated module root (`CCMH`, zCom, KJV, version `0.0.0`, `DistributionLicense=Private`). [Successful run](https://github.com/icfmp/Bible-Resources/actions/runs/46537853989); see `CCMH_NATIVE_VALIDATION.json` for the tested commit, actual compiler/member and native corpus SHA-256, full comparison and limitations. The real native index and raw inspectors agree on 28,792 numbered addresses (no missing/extra); all 24,742 expected adjacent aliases pass native `isLinked`. All 4,049 source sections and 1,250 introduction/outline blocks passed whitespace-insensitive visible-text containment and ordered source-reference/note containment at their expected scope. Eight diatheke probes returned nontrivial content. This does not certify exact whitespace/markup or reference occurrences, introduction ownership, real GUI navigation, or independent editorial review. The seven compiled members are ephemeral and only their hashes are retained. No catalogue entry, release or binary upload. Rights and remaining editorial dossiers are unchanged.

## Final lessons retained

The complete translation and same-editor source comparison cover 1,189 chapters. Exact OSIS reconstruction, native compilation, reference and note occurrence inventory, boundary and whitespace diagnostics and eight real Bible GTK passage/style tests are documented in the final receipts. The owner declined a redundant independent full-corpus pass and discontinued Xiphos testing; neither is represented as a passing independent review. The verified 1.0.0 ZIP is 3,095,541 bytes (SHA-256 `79c396fb06591e0352c195e93cc840d4628ab9f698411440f2d2f914ebf291f8`). Package retention succeeded in [run 46544844791](https://github.com/icfmp/Bible-Resources/actions/runs/46544844791); public publication must be verified separately. For future large works, prioritize automated slot projection/reinjection, single-source support and word-budgeted cohorts; these are improvements to pilot, not claims about the completed CCMH method.
