# Prompt / asset log — AI Inbox Triage

Diagram and cover are built with code (`docs/build_assets.py`, Pillow),
regenerated in this v4 copy on 2026-12-22 after removing internal
version jargon from the header text:
- tool: Python + Pillow, local execution
- prompt / negative prompt / seed / model: NOT APPLICABLE (no generation)
- inputs: box/arrow layout constants in the script; no reference images

The animated `docs/demo.mp4` (synthetic English voice-over, captions in
`demo.srt`/`demo.vtt`, narration text in `docs/demo-script.md`) was
produced in the earlier v3 build. Its exact TTS tool, voice name/ID,
speed, pitch and generation settings were **NOT FOUND** in the source
package and are not reconstructed here; the narration counts in the
video are historical and labeled as such in `docs/demo-script.md`.

| Output | Bytes | SHA-256 |
|---|---:|---|
| docs/architecture.png | 74998 | 287a3b9859b21a26ade59fc93fcfe5211e966fe7690f0bb45cb2b5bf2f3662b8 |
| docs/architecture.svg | 4448 | 2c05b2dc9e3b2474364b76e31dddf03adecf5f2deed04ab25a10d01831c01f52 |
| docs/cover.png | 71042 | c95abb03a6f715c787ec8b05132f42eb06f0a86e545b073affb7ba4d7c5dc534 |
| docs/demo.mp4 | 2128012 | 2e169c288b949d47c8026d37f501c97ed3f47de804b4853fd6eb776ab3c973c2 |

## Regeneration 2026-12-22 (employer stage-3 audit fix)
- Reason: cover/diagram/demo cited stale 70/70 tests + 41/41 Code-node
  cases and the word "importable". Fixed source to 82/82, 74/74 and
  "n8n workflow JSON files (live import not yet tested)".
- Diagram+cover: `python3 docs/build_assets.py` (Pillow, code-drawn;
  prompt/seed/model NOT APPLICABLE).
- Demo: `TTS_CLI=<platform tts> python3 docs/build_assets.py --video`;
  TTS exact input = 7 CAPTIONS strings in docs/build_assets.py (also
  demo.srt/vtt); tool platform TTS CLI `speak`, language en, speed 118,
  voice default (name/ID NOT RETURNED BY TOOL), pitch NOT RETURNED BY
  TOOL. Video 1280x720 24fps H.264 yuv420p + AAC 160k, -14 LUFS, 70.4 s.
- Outputs: architecture.png 74998 B sha256 287a3b9859b21a26ade59fc93fcfe5211e966fe7690f0bb45cb2b5bf2f3662b8;
  architecture.svg 4448 B sha256 a419f5b4ab3f8f776ea580db6a4da14e96681599456c91c45c8b4578b7e4c503;
  cover.png 72971 B sha256 e1db23904ada0d53eebaed527d9b0f22542672202f58ed8358402a0a2397df09;
  demo.mp4 2187312 B sha256 5f211d04d65e2f948ab4ebb649a6d203a794ea60c2c5e2f1f00bfc52073399ed.
- Amendment (same day): demo rebuilt once more for a burned-caption
  spelling fix ("honored"); final demo.mp4 2220786 B, 72.2 s,
  sha256 1d9ac7e8a6573607df2939c2bdfe02bc717ae29463cbaf84474b223066e67df6.
  Cover/diagram hashes unchanged from the entry above.

## Regeneration 2026-12-26 (GitHub daily-publish staging)
- Reason: cover header said "SPEC SAMPLE" and cover/diagram footers said
  "Mock-tested"; relabeled to "REFERENCE IMPLEMENTATION" /
  "Contract-tested" to match the README evidence framing. Evidence level
  unchanged: local contract tests, not live-tested.
- Tool: `python3 docs/build_assets.py` (Python + Pillow, code-drawn;
  prompt/negative prompt/seed/model NOT APPLICABLE, no generation).
- Outputs: cover.png 73540 B sha256 7918306501744bbf34894e6747e05fc4daafd9a84d81569410a9e1388151daee;
  architecture.png 74932 B sha256 dc5b63b1cb0a18acea407b5132fad4232e06345578411947361cf3ccf753db48;
  architecture.svg 4448 B sha256 a419f5b4ab3f8f776ea580db6a4da14e96681599456c91c45c8b4578b7e4c503 (unchanged).
