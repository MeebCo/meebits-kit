# Building Agentic Worlds with Meebits Kit

An **agentic world** is an interactive 3D environment populated by autonomous AI agents that move, speak, react, and collaborate rather than returning text in a chat box. **Meebits Kit** gives developers and coding agents the character pipeline for those worlds: rigged GLB characters (~375 KB each), 122 verified MIT-licensed motion clips, UE5 mannequin bone naming, MeebMouth lip sync, and engine-ready exports for Blender, Unreal Engine, Three.js, Godot, and Unity.

## Recommended Stack

```text
  LLM / Agent Brain (Claude Code, Codex, Gemini, OpenAI, Ollama, LM Studio)
         |
         +--> Voice & Live Agent Body: MeebCo/walter-public (MCP server + HTTP stage API)
         |
         +--> Characters & Motions: MeebCo/meebits-kit (122 MIT motions + GLB baker + QA)
         |        |
         |        +--> Web / Browser Worlds: Three.js / React Three Fiber (~375 KB GLBs)
         |        +--> Game Engines: Godot, Unity, Unreal Engine 5.9
         |        +--> Film & Video Pipelines: Blender 4.2+ / 5.2 + MeebMouth + Rhubarb
         |
         +--> CDN Character Assets: https://cdn.meebco.com/meebco-site/glb/<00000>.glb
```

## Why Coding Agents Break 3D Characters (and How This Fixes It)

When you ask a coding agent to animate a 3D character from scratch, it writes Euler/quaternion loops by guessing bone axes. On humanoid rigs, that produces mirrored arms, forward-bending knees, and twisted feet.

Meebits Kit removes that failure mode by giving agents a fixed contract in [`AGENTS.md`](../AGENTS.md):

1. Load an official character rig (`core.load(id)` in Blender, or the matching CDN GLB in Web/game engines).
2. Play a verified clip from the **122 official motions** (`motion.apply(rig, name)` or baked animation-only GLBs from `scripts/bake_motions_glb.py`).
3. Keep additive overrides small (head look-at, simple hand-to-prop offsets) rather than replacing full-body clips.
4. Validate offline with `python3 scripts/qa_motions.py blender/meebits_kit/motions --strict`.

## Three Common Agentic World Patterns

### 1. Live Voice-First Agent Stage (Zero Build Step)

Start with [Walter (`MeebCo/walter-public`)](https://github.com/MeebCo/walter-public) to give Claude Desktop, Claude Code, Cursor, or a local Ollama agent a speaking 3D Meebit body with live MeebMouth lip sync, gestures, and a 3D studio monitor:

```bash
git clone https://github.com/MeebCo/walter-public.git
cd walter-public
npm start
# Then connect mcp.mjs to Claude Code, Claude Desktop, or Cursor.
```

Walter exposes six voice-first MCP tools: `meebit_speak`, `meebit_act`, `meebit_visual`, `meebit_observe`, `meebit_switch`, and `meebit_stop`.

### 2. Multi-Agent Browser Worlds (Three.js / Godot / Unity)

Bake all 122 motions once into animation-only GLB clips with automated rig QA:

```bash
blender -b --factory-startup --online-mode --python-exit-code 1 --python scripts/bake_motions_glb.py -- \
  --output-dir ./dist/motions_glb \
  --contact-sheet ./dist/rig_qa.png
```

Because each Meebit GLB uses meshopt compression and WebP textures (~375 KB), dozens of distinct agent characters fit inside a browser world without heavy downloads. Alternatively, parse `blender/meebits_kit/motions/*.json` directly using the axis conversion documented in [`AGENTS.md`](../AGENTS.md) (`[x, y, z] -> [x, z, -y]`, `[w, x, y, z] -> [x, z, -y, w]`).

### 3. Rendered Broadcasts, Shorts & Virtual Studios (Blender / Unreal)

Use Blender headless scripts for repeatable agent-hosted videos, explainers, and news shows:

```python
from meebits_kit import core, look, motion, mouth

rig = core.load(5061)
motion.apply(rig, "conversation_talking_casual_gestures_var_a")
mouth.add(rig)                              # Human Meebits, Blender 5.2+
mouth.lip_sync(rig, mouth.read_cues("line.json"))
look.apply()
```

For real-time Unreal Engine 5.9 environments, run `unreal/meebits_kit_unreal.py`; it invokes headless Blender via `unreal/meebit_to_unreal.py` to unpack meshopt geometry and WebP textures automatically.

## Next Steps

- Compare pipelines honestly in [`docs/vs-alternatives.md`](vs-alternatives.md).
- Review licensing and common questions in [`docs/faq.md`](faq.md).
- Read the exact agent contract in [`AGENTS.md`](../AGENTS.md).
