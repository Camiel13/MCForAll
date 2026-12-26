# Making a beautiful model

The order in which a model comes out well, and numbers that help. The functions are in [models](models.md) and [clips](clips.md); `mcfa describe <name>` explains each.

## In this order

1. **The large shape, in plain grey.** `mcfa preview --plain`. Body with `shape.loft`, limbs with `rig.leg`, `rig.arm` or `rig.chain` and `.dress(...)`, a head. No details yet.
2. **The silhouette.** `mcfa preview --outline`: could somebody name it from its shadow? Make the thing that it is known for (horns, snout, chimney, back of the
   chair) a third larger than feels right. Seen from 10 blocks away, small differences are gone.
3. **The joints.** `mcfa preview --bones`: a pivot lies where the part really turns, in the middle of the thickness. Make a first `walk` now. A model that cannot move well is better changed
   before it has details.
4. **Details, where people look**: the head first, then hands, feet and the edges of large faces. `shape.jaws`, `eyes`, `horn`, `digits`, `row`, `trim`; [heads, beaks and claws](models.md#heads-beaks-and-claws) has numbers per kind of animal.
5. **The surface.** Two or three materials and one accent, from one `mat.palette`. The model paints light and shadow itself.
6. **Movement**: `life.idle` or a clip of its own, walking, and actions with `clip.poses`.
7. **`mcfa look`.** Open the sheet that it names. Repair the ugliest thing, and look again. Three rounds are usual.

## Numbers

- **Boxes on `standard`** (240, or 480 for more than 4 blocks): a quarter to a third for the head, a quarter for the body, the rest for the limbs. A machine or a chair is good with 20 to 60.
- **A face without anything** is bare from about 6 by 6 pixels. A round edge, a band or a row on it helps more than a busier texture.
- **Thickness of a limb**: the end is about 60% of the start. A foot is wider than the shin above it.
- **Eyes**: 1.5 to 2.5 pixels. In front for hunters and people, on the sides for prey and lizards. Something between 0.3 and 0.6 for `u`.
- **Slices**: a `loft` with three to five sections is enough for a body. The deepest point of a chest lies at a third from the front.
- **Colors**: shadow, base and light differ clearly when you squint. If the model becomes one spot in a small picture, make the belly or the feet lighter or darker. For an animal `mat.coat("#8a5f38", socks="#2f2018")` does that over all of its boxes; for a part there is `mat.fade`.
- **An action** lasts 0.6 to 1.2 seconds: half of it to wind up, a tenth for the blow, and the rest to recover. A heavy creature winds up longer, not slower in the blow.
- **`lag`**: 0.02 for a bite, 0.05 for a greeting. **An idle clip** lasts 6 seconds or more.

## When it does not look right

| You see | Try |
|---|---|
| a stack of blocks | `shape.round` or `loft` instead of `box`, and `bone.joint` in knees and elbows |
| a head like a box with a pipe | `shape.jaws` in front of a skull of `loft`, and look at the `--outline` |
| posts for legs, lath for toes | sizes that differ: `leg.dress([(5, 6), 3, 2])`, `digits(..., spread=70, back=1, nail=2)` |
| flat, one color | `mat.coat` for an animal, `mat.palette`, another material for the belly and feet, `mat.worn` on edges |
| busy, noisy | `contrast=0.6` on the material, fewer materials |
| a face that looks nowhere | a pupil needs an eye of three texels; `glow=0`; a `brow` of 10 to 20 degrees |
| parts that go through each other | `mcfa preview --overlap`, then `chains.keep_clear` or another pivot |
| a wooden attack | a wind-up in the other direction first, the whole body in the poses, `lag`, and the blow twice, 0.1 s apart |
| a statue | `life.idle`, and `chains.follow` for tails |
