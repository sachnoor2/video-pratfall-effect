# Pratfall Effect 3D Video — Hidict Studio

> **Rulebook compliance**: All non-negotiables from the Hidict Studio video rulebook (hidict-video-rulebook skill) are observed.
> Render only on GitHub Actions `ubuntu-latest`. New repo per video, public for the render, private after artifacts secured.

## Pipeline Overview

```text
brief.json ──► narration.json ──► voice WAVs ──► build_manifest.py ──► manifest.json
     │                     │                     │
     ▼                     ▼                     ▼
 world.json ──► shotlist.json ──► scripts/build_world.py ──► scenes/world.blend
                                                        │
                                                        ▼
                                              scripts/render_frames.py ──► frame_######.png
                                                                │
                                                                ▼
                                                              stitch.py (ffmpeg) ──► out/video.mp4
                                                                │
                                                                ▼
                                                              QA gate (ffprobe/blackdetect/silencedetect)
                                                                │
                                                                ▼
                                                            verified MP4
```

## Build Order

1.  **Script & Voice** – Write `narration.json` in Hinglish (Hindi narration in Devanagari with accurate English science terms; Roman Hinglish captions). Voice is generated with the free Piper Pratham model on the GitHub Actions runner (no credits, no approval gate): `python3 scripts/generate_voice.py`. WAVs are measured into `manifest.json`.
2.  **Manifest** – Run `python3 scripts/build_manifest.py`. It measures every processed WAV and writes `frames = round((seconds + pad) * fps)` into `manifest.json`. Never type these numbers by hand.
3.  **World** – Configure visual language in `world.json` (palette `#0E1117` navy, `#FDCB6E` gold, `#00CEC9` teal, `#E17055` coral, sets, cameras, lighting, character spec, props, simulations, fps). Then:
    ```bash
    blender -b -P scripts/build_world.py -- --out scenes/world.blend
    ```
    A single `world.blend` holds all three sets, one character rig, and one lighting language.
4.  **Shot List & Ledger** – The `shotlist.json` declares each shot's `stateIn`, `stateOut`, `cameraIn`, `cameraOut` and simulation type. State handoffs are unbroken: `cameraOut(N) == cameraIn(N+1)` and `stateOut(N) == stateIn(N+1)`. One deliberate hard stop is allowed on the twist.
5.  **Render** – On a fresh repo:
    ```bash
    # make public so GitHub Actions runs on free minutes
    gh repo edit <owner>/video-pratfall-effect --visibility public --accept-visibility-change-consequences
    # dispatch
    gh workflow run render.yml
    # watch actions; download artifact, verify frames, run QA
    # make private again
    gh repo edit <owner>/video-pratfall-effect --visibility private --accept-visibility-change-consequences
    ```
6.  **Assembly** – `scripts/stitch.py` encodes the PNG sequence + audio into `out/video.mp4` (h264 CRF 20, yuv420p, AAC).
7.  **QA** – Run `python3 scripts/qa.py`. Checks: ffprobe duration+codec; volumedetect; blackdetect; silencedetect; manifest sanity.
8.  **Deliver** – Keep the MP4 local/private while edits are pending; deliver the verified local MP4 for Rahul's separate publishing decision. Stop compute once secured.

## Local Development (for script authors only)

```bash
# verify the frame set is contiguous
python3 scripts/verify_frames.py --total 2508

# run QA checks on the final MP4
python3 scripts/qa.py

# measure WAVs → write manifest.json frame counts
python3 scripts/build_manifest.py
```

Note: Blender is not required locally. The world is built and rendered on GitHub Actions (`ubuntu-latest`) via `render.yml`.

## Production (one video)

```bash
# 1. Create a brand‑new repo
gh repo create video-pratfall-effect --public --description "Hidict Studio Pratfall Effect short"
cd video-pratfall-effect

# 2. Add all scaffold files (already committed in this chat)
#    (narration.json, world.json, shotlist.json, scripts/, brief.json, manifest.json, etc.)

# 3. Make public before first render
gh repo edit <owner>/video-pratfall-effect --visibility public --accept-visibility-change-consequences

# 4. Dispatch the render
gh workflow run render.yml

# 5. After the job finishes and artifacts are secured:
gh repo edit <owner>/video-pratfall-effect --visibility private --accept-visibility-change-consequences

# 6. Deliver the verified MP4 to Rahul.
```

## Secrets (never in repo)

| Secret | Used by | Set where |
| --- | --- | --- |
| AGENT_WEBHOOK_URL | notify workflow | repository settings → secrets |

A key pasted into a document, PROGRESS.md, a workflow or a commit is already leaked — it survives in git history and every clone. Rotate it at the provider, set the new value in repository settings, reference it only as `${{ secrets.NAME }}`.

## What This Repo Contains (at the time of this write‑up)

- `narration.json` – Hinglish script, 7-beat Pratfall Effect arc
- `world.json` – continuity bible: palette, sets, cameras, lighting, character, props, simulations
- `shotlist.json` – 14 shots, state ledger, camera handoffs, simulation types
- `scripts/build_world.py` – Blender headless builder (collections, sets, rigified character, lights, cameras, animation)
- `scripts/render_frames.py` – Blender render of absolute PNG frames `frame_######.png`
- `scripts/verify_frames.py` – exit 2 on missing/duplicate frames
- `scripts/build_manifest.py` – measure WAV → write `manifest.json` frame counts
- `scripts/stitch.py` – encode PNG sequence + audio → `out/video.mp4`
- `scripts/qa.py` – ffprobe/volumedetect/blackdetect/silencedetect + manifest sanity
- `manifest.json` – placeholder (overwritten after voice stage)
- `brief.json` – video metadata, payload, anti-fluff list
- `.github/workflows/render.yml` – GitHub Actions render pipeline
- `README.md` – this file
- `memory/COMPLETED_TOPICS.md` – completed topics list (Pratfall Effect added only after a successful run)

## What Still Needs to Happen

- **Voice** – Generated with free Piper Pratham on the GitHub runner (no credits, no approval gate); `scripts/generate_voice.py`
- **Actions render** – Dispatch the workflow; make repo public before, private after
- **Visual QA** – Human review of one frame per scene (no clipped text, overlaps, .notdef boxes, literal escapes); verify joins; confirm motion carries across every cut
- **Final thumbnail** – Polished 16:9 watermark-free image

## Rulebook Highlights Re‑asserted

1. Render only on `ubuntu-latest`; public-for-render / private-after-artifacts cycle.
2. Scene length derived from measured audio; never typed.
3. One `world.blend`; cameras named by shot list, never scene files.
4. Frames absolute and contiguous `frame_000000.png` … `frame_NNNNNN.png`.
5. Every shot hand-off: `cameraOut(N) == cameraIn(N+1)`; no shot at rest (one hard stop allowed on the twist).
6. At least three simulation languages; none over ~35% of runtime.
7. Every video ships a mechanism, a number and a consequence.
8. Voice generated with free Piper Pratham on the GitHub runner (no credits, no approval gate).
9. Verify every frame index; open one frame per shot; ffprobe the MP4.
10. Never claim a duration, stream, level or result that was not measured.
