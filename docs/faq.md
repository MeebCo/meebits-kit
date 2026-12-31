# Meebits Kit FAQ

## Can I use Meebits as 3D bodies for AI agents?

Yes, with the right character permission. Technically, each Meebit is a rigged ~375 KB GLB using Unreal Engine 5 mannequin bone naming (`87` bones for male and non-human types, `95` for female), ready for Blender, Unreal, Three.js, Godot, and Unity. Pair Meebits Kit with [Walter (`MeebCo/walter-public`)](https://github.com/MeebCo/walter-public) to run a voice-first 3D AI agent with live MeebMouth lip sync, local or cloud LLM brains, and a built-in MCP server.

## Is Meebits Kit the same as `meebits-blender-utils`?

No. `meebits-blender-utils` is a retired 2021 community repository that depended on an older download service. **Meebits Kit** (`MeebCo/meebits-kit`, current release `v0.3.0`) is the official maintained toolkit from MeebCo supporting Blender 4.2+ (tested on 5.2), Unreal Engine 5.9, MeebMouth lip sync, and 122 official motions.

## Does Meebits Kit work without Blender?

Yes for reading motions and loading GLBs. All 122 motions live in `blender/meebits_kit/motions/*.json` as plain engine-agnostic JSON files documented in [`AGENTS.md`](../AGENTS.md), and `scripts/qa_motions.py` validates them with Python 3.10+ only. You need Blender only for the add-on UI, MeebMouth Geometry Nodes, CLI renders, batch GLB baking (`scripts/bake_motions_glb.py`), and the Unreal importer's meshopt/WebP decompression step.

## Why do AI agents fail at animating 3D characters from scratch?

Coding agents rarely track parent-space vs. root-space rest orientations correctly across bone hierarchies. When they invent keyframes by hand, rigs end up with mirrored arms, backward knees, and twisted feet. Meebits Kit solves this by bundling 122 pre-baked, QA-checked official motions across `male`, `female`, and `visitor` skeletons and documenting exact coordinate conversions in `AGENTS.md`.

## How do I add lip sync to a 3D agent?

- **In Blender 5.2+ (Human Meebits only):** Use `meebits_kit.mouth.add(rig)` and `mouth.lip_sync(rig, cues)` with Rhubarb Lip Sync JSON cues.
- **Live in the browser (real-time agents):** Use [Walter (`MeebCo/walter-public`)](https://github.com/MeebCo/walter-public), which ships pre-baked MeebMouth pose packs (`poses-male-high.json`, `poses-male-low.json`, `poses-female-high.json`) driven by the audio playback clock.

## What license covers the code, motions, and characters?

- **MIT License:** Covers all code in `MeebCo/meebits-kit`, all 122 official motion JSON files, and the MeebMouth Geometry Nodes setup. You may use, modify, and ship them commercially.
- **Meebits Holder License (`https://meebits.com/legal/license`):** Holders keep full personal and uncapped commercial rights to their own Meebit(s).
- **Meebits Public & Builder License v1.0 ([`LICENSE-ART.md`](../LICENSE-ART.md) / `https://meebits.com/legal/public-license`):** Non-holders may build Meebits into games, apps, AI agents, agentic worlds, videos, streams, open-source templates, and research up to **US$100,000 gross revenue per entity** (rolling 12 months, including affiliates), as long as they do not infringe MeebCo corporate marks (for example, do not call a project "The Meebits Game") and do not monetize individual unowned Meebits. Above US$100,000 per entity, written permission from MeebCo (`legal@meebco.com`) is required.

## Where do the 3D models download from?

Characters fetch on demand from `https://cdn.meebco.com/meebco-site/glb/<00000>.glb` (zero-padded to five digits, for example `08506.glb`). No account or API key is required, and downloads cache locally so subsequent loads work offline. No character models are stored inside this repository.

## How does Meebits Kit compare to Ready Player Me or VRM?

See the full side-by-side table in [`docs/vs-alternatives.md`](vs-alternatives.md). In short: Ready Player Me shut down its public platform and runtime APIs; VRM packs are strong when you want anime styling or CC0 artwork; Meebits Kit fits teams who want lightweight (~375 KB) stylized characters, a single UE5 mannequin rig, 122 verified MIT motions, and built-in agent/MCP tooling.
