# MeebMouth for Blender

**Human Meebits only. Unauthorized commercial use is prohibited.**
You must own each Meebit you use commercially or have a valid licence from its holder
covering that use. Check each character in your project.

- **You own it.** You may use it commercially and license others to use it under the
  [Meebits NFT License Terms](https://meebits.com/legal/license).
- **You have a licence from the holder.** Use the Meebit only as that licence allows.
  A holder can hire an animator or license a brand to use their Meebit in a campaign.
- **It is explicitly available for public use.** Follow the public-use terms.
  Public use is noncommercial only. It does not authorize ads, sponsorships, brand
  promotions, paid client work, merchandise or monetized content. This includes ads
  that are free to watch.

If none of these permissions applies, do not use the Meebit. Downloading a model,
animating it with MeebMouth or modifying it with AI gives you no rights to the artwork.

Bailey made MeebMouth for MeebCo. The Blender extension includes the Geometry Nodes
modifier, its support groups and three materials. It contains no characters or recordings.
The MIT licence covers the software, including the nodes. It grants no rights to the artwork.

## Try it in Blender 5.2 or newer

1. Install the [Meebits Kit extension](https://github.com/MeebCo/meebits-kit/releases/tag/v0.2.1)
   from disk. In the 3D Viewport press **N**, open **Meebits**, enter the token number of
   your Human Meebit and click **Load Meebit**.
2. Select one rig in Object Mode. In **MeebMouth | Humans only**, click **Add MeebMouth**.
   Press Play. **Auto-Talk** generates speech motion and blinks without any sound.
   Body motion still comes from the rig. Eye darts and automatic head turns start off.
3. For hand animation, switch **Mode** to **Manual**. Move the sliders and keyframe
   them as you would other Blender properties. Try AA for a wide opening or L for a raised
   tongue. Smirk is an expression. To return to the original closed face, set all sliders
   to zero. To undo setup immediately, use Blender's Undo.

The modifier sits above the head's armature. It draws the hair, hat, glasses and other
head accessories, so the kit hides the originals. Leave **Cut Accessories** off.
The mouth sits high for stubble and low for a full beard. If a mask covers the mouth,
it will still cover the animation. For more controls, select the head and open Modifiers.

## Sync a recording

To try the timing without a recording, download [the example JSON](assets/meebits.json),
set the scene to 24 fps and import it at frame 1. Step through frames 1 to 13.
The word “Meebits” uses M, EE, B, IH and TS for 2, 3, 2, 2 and 3 frames. Both M and B
close the mouth. It returns to rest on frame 13.

For your own line, run [Rhubarb Lip Sync](https://github.com/DanielSWolf/rhubarb-lip-sync)
separately on a recording you have permission to use.

```sh
rhubarb -f json --extendedShapes GHX -o line.json line.wav
```

1. Apply body motion first. **Play Motion** sets the scene frame rate to match the clip.
   If you change the frame rate later, import the cues again. In the Video Sequencer, add the recording as a
   sound strip and put the playhead on its first frame.
2. Select the Human rig. Click **Import Rhubarb JSON** and choose `line.json`.
   The start frame defaults to the playhead. The kit reads the cue times in seconds
   and creates stepped **Viseme Index** keys. The JSON contains timing, no audio.
3. Make sure the timeline covers the recording, then press Play. Importing again
   replaces that head's Viseme Index keys. Combine lines into one cue sheet if you
   want them all on a single track. Use the Dope Sheet to adjust individual keys.

| Rhubarb cue | Index | Mouth shape |
|---|---|---|
| A or X | 0 | Closed for M, B, P or rest |
| B | 1 | EE, teeth visible |
| C | 2 | EH, slightly open |
| D | 3 | AA, wide open |
| E | 4 | AO, rounded |
| F | 5 | OO, narrow |
| G | 6 | F or V, teeth at the lip |
| H | 7 | L, tongue raised |

## From a script

With the repository's `blender` directory on your Python path, select a Human rig
loaded by the kit in Blender. This example uses the same included timing file.

```python
import bpy
from meebits_kit import mouth

rig = bpy.context.active_object
mod = mouth.add(rig)
cues = mouth.read_cues(str(mouth.ASSET.with_name("meebits.json")))
mouth.lip_sync(rig, cues, start=bpy.context.scene.frame_current)
```
