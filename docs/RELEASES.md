# Drawbridge 1.0.1 release facts

Drawbridge 1.0.1 cleans up temporary script environments and traces in direct test sessions. The private test runner retains its per-worker caches for the duration of each run. The package keeps the stable 1.0.0 interfaces and uses Conric 1.0.1 for configuration. It preserves the mirror formats and lets a caller grant brokered transcription for specific physical PDF pages. The independently installed Vellric 1.0.0 receives only the selected job’s descriptor pair. Accepted text appears under the original page citation. A refusal keeps the independent reading. Ordinary jobs receive no model channel. See [usage](USAGE.md) for the API and configuration contract.

## Public artifacts

The intended downloadable files are `drawbridge-1.0.1-py3-none-any.whl` and `drawbridge-1.0.1.tar.gz`. The source archive includes the lock, exact build constraints, source, public product tests/fixtures and notices. Dependency native binaries, private phase proof, operational logs, downloaded trial decks and their derivatives are excluded. Conric uses its published `v1.0.1` tag. Optional Quillric remains at `v0.1.0`. The lock records both exact revisions. Conric remains a public Git dependency, so the destination is GitHub Releases rather than a package index. Follow [installation](INSTALLATION.md).

## Product boundaries

- Ordinary transitional PowerPoint packages produce `drawbridge.mirror.v2` with `unit: slide`, one canonical section per source slide and separately mapped associated notes. Hidden and native-text-free slides remain explicit. Builds do not become extra slide sections. Existing v1 behavior remains supported.
- Notes selection is explicit through API, CLI and configuration. Excluding note text is not complete asset/link-inventory redaction and grants no publication permission. Whole-deck speaker notes are not invented from notes-master boilerplate.
- Binary, macro-bearing, template, slideshow, encrypted and Strict OOXML ingestion, slide rendering, visual fidelity and provider execution are not claimed. See [the PowerPoint guide](POWERPOINT.md) for admission, containment and resource limits.
- Fresh installed PPTX qualification targets macOS arm64 and Linux aarch64 with Python 3.12.12; fresh installed native/configured/OCR PDF qualification targets macOS arm64 only. Linux seccomp controls deny network/process execution but do not provide filesystem isolation; macOS uses its documented Seatbelt profile and sampled RSS watchdog. Windows and other installed-platform qualification remain outside these claims.
- PDF parsing/rendering/OCR continues to use independently installed Vellric. Drawbridge's MIT core does not import or vendor its AGPL engine. Dependencies retain their own component licenses, including the selected lxml wheel's independent native notices; see [licensing](LICENSING.md).

## Validation surfaces

The release qualification checks exact metadata and preserved dependency pins, allowlisted source/wheel contents and notices, rebuilding the wheel from public source, and fresh installed native/configured/OCR/PPTX API/CLI/configuration behavior. Actual CI results, signing and downloaded-byte verification are separate release evidence. No public CI result is represented as proof of an unrun human sample review.

The retained maintainer checkout owns full private historical acceptance and runs its complete gate. A fresh public clone omits that ignored proof, so it cannot replay the private methodology-acceptance portion of `./bin/check all`. Public CI's `./bin/test` checks the product test suite with declared prerequisites; it does not replace the maintainer audit. This known limitation does not require publishing private proof or adding a new public-history gate to artifact qualification.

Human review of the first-party sample remains open for slide order, labelled associated notes and readability. Automation proves the declared extraction and installed boundaries, not whether the result meets the operator's needs. [Create the sample](POWERPOINT.md#reproducible-first-party-sample) from matching public source and compare notes included/excluded before sharing a mirror.
