# MHCC classic — evidence map

**Begin with [the editorial summary](../README.md)** and the exact [reconstructed-source manifest](../../CLEANUP_MANIFEST.json). Most material here documents *why* a specific rule was accepted, not a procedure to repeat for a new translation.

## Version 1.1.0 — reconciled candidate evidence

- [Reversible source ledger](release-1.1.0/SOURCE_LEDGER.json), [native receipt](release-1.1.0/NATIVE_RECEIPT.json), [package receipt](release-1.1.0/PACKAGE_RECEIPT.json), [BRNP](release-1.1.0/BRNP.json), [incremental reader proof](release-1.1.0/incremental-native-reader.json).
- [Owner-authorized release record](../releases/MHCC-1.1.0.md). Original 1.0.0 source and release proofs remain archived.

## Version 0.1.2 — historical evidence

- [Incremental native and reader proof](release-0.1.2/incremental-native-reader.json): direct 0.1.1→0.1.2 comparison and exact payload hashes.
- [Reversible structural ledger](release-0.1.2/structure-ledger.json), [BRNP after report](release-0.1.2/brnp-after.json), [native parity](release-0.1.2/native-receipt.json), [real reader receipt](release-0.1.2/reader-receipt.json).
- [Release notes](../releases/MHCC-0.1.2.md).

## Version 0.1.1 — historical evidence

| Question | Useful document |
| --- | --- |
| Which editorial changes were actually accepted? | [Decision summary](release-0.1.1/0.1.1-editorial-disposition.md) and [archived approved rebuild manifest](release-0.1.1/review-manifest.json) |
| Why are there 24 aliases to 17 sections? | [Passage-indexing decision](release-0.1.1/reader-oriented-indexing-decision.md) |
| Who owns the original chapter-only commentary? | [Introduction ownership](release-0.1.1/native-intro-text-ownership.md) |
| Why is the OSIS master a reconstruction, not original authoring XML? | [OSIS transport boundary](release-0.1.1/original-osis-transport-preflight.md) |
| What validates corrected `zCom` rather than unchanged stock? | [Rebuild validation contract](release-0.1.1/rebuilt-commentary-validation-contract.md) |
| How were rights and distribution approved? | [Rights record](release-0.1.1/mhcc-0.1.1-editorial-rights-acceptance.md), [final release](../releases/MHCC-0.1.1.md) |

The two `*-DRAFT.json` **private candidate machine receipts** in `release-0.1.1/` remain because existing historical workflow references still use them; they do **not** authorize a current publication or replace final approved source/native hashes. Do not convert this into a new approval gate.

For pre-0.1.1 source-edition comparisons, use the [short stock research index](stock-research/README.md). The archived original CrossWire source scans, CCEL differences and version 0.1.0 proof are not a reason to rewrite the released 0.1.1 commentary.
