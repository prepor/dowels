# Dowel Wall Storage: hooks, holders and the shelf bracket

Generic holder dimensions and qualified conditional ranges are documented in [generator/README.md](generator/README.md#generic-holder-dimensions). The Ring holder carries weight through an item shoulder or head resting on its top; friction-only suspension is not qualified.

A hook is a **hook clamp** (Ø46, two M4 bolts), plus one printed **J hook**. The clamp goes onto a rod that is already on the wall, without drilling it. The J hook drops into the clamp front's dovetail receiver and is locked by one hidden M3 × 12 from below. An optional friction **cover** hides the clamp bolts. The whole wall, the wall-mount options and the shopping list are in the [README](README.md).

**Coupons and first real parts printed (the Ring holder, clamps); nothing load-tested; no load rating.** The CAD checks establish geometry, not strength, grip, creep or how well it prints.

![J hook on a hook clamp, on a wooden rod](drawings/accessories/hero-hook-j.png)

## Parts

All in `print/accessories/` (STL, in print pose) and `cad/accessories/` (STEP), built by `scripts/accessories.py` into the native `cad/accessories/accessories.FCStd`; the Horn and Soft J by `scripts/hook_shapes.py`, the Ring and U holders by `scripts/ring_holder.py` and `scripts/u_holder.py`, the shelf bracket and its adapters by `scripts/shelf_bracket.py`.

| Stem | Part | Per hook | Print pose |
|---|---|---:|---|
| `clamp-rear` | Rear saddle Ø46 × 9: crossed rounded grip ribs, two captive M4 nuts in the shared nut pocket (below), loaded from the back | 1 | Back face on the bed; support-free except the nut-pocket roofs (two-layer stepped bridges). Keep the crush ribs |
| `clamp-front` | Round front: 45° flanks, a 24 mm bed flat, recessed bolt heads, the top-entry dovetail receiver and the lock web | 1 | **Upright on its 24 mm flat, with a brim** (narrow rear legs). Qualify the stepped 6.3 mm lock-recess bridge on the coupon |
| `cover` | U cover, open at the top: seats on the front face, two ribbed plugs in the bolt-head recesses | 1, optional | Face down, plugs up; 0.3 mm bed bevel |
| `hook-j` | Integral J hook: 22 mm plate, full-height tongue, 35 mm reach, 9 mm arm floor, captive M3 lock nut | 1 | Upright on the tongue and the flat arm bottom. Qualify the 6.58 mm nut-slot roof on the coupon |
| `hook-j-deep` | J hook with 45 mm reach (+10 mm); same tongue, plate, lock, 22 × 9 mm floor, R10 root and R3 lip | instead of `hook-j` | as `hook-j` |
| `hook-horn-35`, `hook-horn-45` | **Horn** (below): `hook-j`'s tongue, plate and lock with one concave sweep from the plate top down into the bowl, tapering to a slim round lip; 35 or 45 mm reach | instead of `hook-j` | Standing as it hangs, no supports (`scripts/hook_shapes.py`) |
| `hook-soft-35`, `hook-soft-45`, `hook-soft-55` | **Soft J** (below): `hook-j`'s footprint rounded and tapered 22 → 19 mm, a round R5 tip and a full round lip; 35, 45 or 55 mm reach | instead of `hook-j` | as the Horn |
| `fit-coupon`, `fit-coupon-2` | Calibration prints (below) | once | Upright, as arranged |
| `ring-holder` | Ring holder (a test print, below): `hook-j`'s tongue, plate and lock nut plus a C-ring for the maintainer's floor pump | instead of a hook | Standing as installed, no supports (`scripts/ring_holder.py`) |
| `ring-coupon` | Three 8 mm slices of the ring-holder ring at three fits (below), the record of the maintainer's test | once, done | As arranged, no supports |
| `u-holder` | U holder (below): `hook-j`'s tongue, plate and lock nut plus a horizontal U collar for four tennis or squash rackets | instead of a hook | Collar flat on the bed with the tongue bottom, no supports (`scripts/u_holder.py`) |
| `shelf-bracket` | Shelf bracket A2 (below): 150 × 174 × 12 mm, an arch with three ties, under a shelf board, on two hook clamps on one dowel | 1 a bracket | Flat, 12 mm high, no supports (`scripts/shelf_bracket.py`) |
| `shelf-adapter-top`, `shelf-adapter-bottom` | The bracket's two fork adapters: `hook-j`'s tongue, plate and lock with a fork that takes the bracket's lug | 1 each a bracket | Standing as installed, no supports |
| `shelf-fork-coupon` | Five fork gaps and five M3 nut pockets, notched 1–5 (below) | once | On its 4 mm base, as arranged, no supports |

The nut-pocket coupon for the rear saddle's pockets is `print/wall-clamp/nut-pocket-coupon.stl` (the README, option B): one pocket for every captive M4 nut. Material: graphite PLA-CF (default) or warm-stone PETG. The M3 clamp versions and the rectangular family (clamp, cover, `hook-j-rect` and its deep and new-shape variants) were dropped on 2026-10-29.

`hook-j-deep` extends the straight arm by 10 mm and translates the unchanged lip; its tongue, back plate, M3 slot, lock and print pose stay the same. At **5 kg (49.05 N)**, nominal arm-root interlayer tension is **5.54 MPa**, versus **4.31 MPa** for the 35 mm hook. With the existing conservative **50 N** model these are **5.65 vs 4.39 MPa** (+28.6%); arm-floor tension along layers is **7.58 vs 5.89 MPa**. The root section is measured identical to the parent's, so the stress rises exactly with the measured reach (45 / 35): **about 3.9 kg on a deep hook gives the same root stress as 5 kg on `hook-j`**. This is an equal-stress comparison, not a material safety factor or load rating; layer adhesion and creep remain untested.

### New hook shapes: Horn and Soft J

![Horn and Soft J next to hook-j, unprinted](drawings/accessories/hook-shapes.png)

The maintainer's two chosen shapes (from the concepts), built by `scripts/hook_shapes.py`. Behind the plate front each part **is** `hook-j.step` as saved: the tongue with its −0.05 mm press fit, the 22 × 4 plate (not rounded), the lock bore, the captive M3 nut slot. So the fit, the cover's seat, the lift-off and the lock from below are `hook-j`'s, and they go on every mount `hook-j` goes on. The arms stay inside the cover's open seam, so the cover still pulls off forward with the hook in place. The reach is a parameter (one more size is one more entry in `REACHES`).

Load figures, all **equal-stress comparisons with `hook-j` at 5 kg, not ratings** (unprinted; no stress concentration, anisotropy or creep): *root* is the load on this hook that gives `hook-j`'s 5 kg interlayer root stress (4.31 MPa, the `accessories_check` model); *arm* the load that gives `hook-j`'s along-layer arm stress (4.27 MPa, the real moment on the real section at each cut); *lip* the pull straight out into the room on the lip top that gives `hook-j`'s 5 kg root stress.

| Part | Reach | Front from the wall (hook clamp) | Mass (PETG) | Root | Arm | Lip pull |
|---|---:|---|---:|---:|---:|---:|
| `hook-j` (reference) | 35 | 83 | 19 g | 5.0 kg | 5.0 kg | 81 N |
| `hook-j-deep` (reference) | 45 | 93 | 22 g | 3.9 kg | 3.6 kg | 81 N |
| `hook-horn-35` | 35 | 83 | 16 g | 5.0 kg | 4.0 kg | **29 N** |
| `hook-horn-45` | 45 | 93 | 18 g | 3.9 kg | 2.9 kg | **32 N** |
| `hook-soft-35` | 35 | 83 | 18 g | 5.0 kg | 5.0 kg | 82 N |
| `hook-soft-45` | 45 | 93 | 21 g | 3.9 kg | 3.6 kg | 81 N |
| `hook-soft-55` | 55 | 103 | 23 g | 3.2 kg | 2.8 kg | 81 N |

The thing to test is the **Horn's slim lip**: about 29–32 N pulling its lip top outward gives the root stress `hook-j` sees at 5 kg, against about 81 N on `hook-j`'s lip. Its lip also rises higher above the bowl (13.4 mm; `hook-j` 11). The Soft J's lip takes the same pull as `hook-j`'s (81–82 N) and rises 11.2 mm.

**Print:** PETG, as it lies in the STL: standing as it hangs (tongue, plate and arm floor on the bed), no supports. Every face off the bed rises at 45° or steeper; the only flat roofs are `hook-j`'s own nut-slot roof and lock-bore closure. 0.2 mm layers, 4 wall loops, 40 % infill, seam "Back" (on the tongue). Press the M3 nut into the slot from the back, as for `hook-j`.

**Checks** (`scripts/hook_shapes_check.py`, 8 timed gates, each with negatives, `cad/accessories/hook-shapes-checks.json`): the STEP is the fresh build and each STL is byte for byte its print mesh (sha256); one clean solid with tight edge tolerances; the tongue, plate and lock identical to `hook-j`'s; support-free at 45° on the exact surfaces and on the STL; the root and arm stresses above; the lip and tip; clear of every clamp, cover and the rod through the 50 mm lift; the L-key below. `integrate.py` then checks every new head at every published height limit on all three wall mounts, at 125 and 135 mm on one rod in every mix with `hook-j`, and with the L-key, measuring only the pairs that involve the new head (the rest is `hook-j`'s accessory, checked at the same places). The placement rules apply unchanged.

![Exploded: rear saddle, front, J hook, cover](drawings/accessories/exploded.png)

## Interface

Clamp-local coordinates: rod axis x = y = 0, receiver centre z = 0, +y into the room, the wall at y = −21 (the 10 mm gap). Global placement adds (rod x, 21, height).

- **Rear saddle** y −15.5…−6.5 (9 mm), the front's back face at −5.3: 1.2 mm clamping gap. The rounded ribs bite a nominal 0.2 mm into the wood. The nut pockets open at the back face (y −15.5); their roofs, the nuts' bearing face, are at y −11.9.
- **Front:** its receiver face at y 23, the receiver floor at 16 (16 mm wide at the rear, 10 mm at the mouth, 7 mm deep), a real stop at z −14. The bore-to-floor web is **4.85 mm** (the front was thinned 5 mm toward the rod).
- **J hook** (on a clamp, after the fronts' 5 mm setback): the tongue runs z −14…+23 with a 0.4 mm bottom chamfer, its plate y 23.3…27.3, the arm floor at z −5 from y 37.3 to 52.3, the tip rising to z +6, its front face at y 62.3. The deep hook's floor runs to y 62.3 and its front face is at y 72.3. Once the lock is out a hook lifts straight up: 38 mm frees the tongue; keep 50 mm clear above.
- **Lock:** M3 × 12 vertical at (x 0, y 19.5), from below. Its head bears under a 5 mm web at z −19; it engages the full 2.4 mm of the M3 nut and ends at z −7, 1 mm short of the blind bore. The nut sits in the hook's tongue behind a 0.35 mm lip with a 45° entry ramp: press it in once.
- **Cover:** back face on the front face (y 23), 4.3 mm thick (face at 27.3, flush with the hook plate), two 3.5 mm plugs into the Ø7.5 head recesses with three crush ribs each. The plugs engage horizontally, so the cover comes off **straight forward**. It is open at the top: the hook lifts out with the cover in place.

`DiscRadius` and `BoreRadius` in the model's parameter sheet drive native expressions; other dimensions are edited in their features or in the builder. It is not a fully constrained configurator.

## Fits: the maintainer's coupon results

| Fit | Production value | Coupon | One-number switch |
|---|---|---|---|
| Dovetail tongue flanks | **−0.05 mm** per flank: a press fit | `fit-coupon-2`, the three-notch pair: the maintainer's choice for the first real hook | `HOOK_FLANK_CLEARANCE = 0.0` in `scripts/accessories.py` gives the fallback, the four-notch pair: exact size plus two 0.15 mm ramped crush ribs per flank |
| Cover plugs | **0.25 mm** radial rib crush | `fit-coupon-2`, the 0.25 mm plug: the maintainer's choice | `plug_crush` |

- **`fit-coupon`** (11 specimens: tongues at 0.10 / 0.15 / 0.20 mm flank clearance, nut and lock bridges, plugs at 0.05 / 0.15 / 0.25 mm). The maintainer's result: all three dovetail pairs too loose, and the cover plugs too loose. So coupon 2 was made tighter.
- **`fit-coupon-2`** (12 specimens: four short pairs, 1 notch +0.05, 2 notches 0.00, 3 notches −0.05, 4 notches 0.00 with ribs; three plugs at 0.25 / 0.35 / 0.45 mm; one socket). The maintainer's result: the three-notch pair (−0.05 mm press fit) for the first real hook, with the ribbed exact-size four-notch pair as the fallback; the 0.25 mm plug.

Keep both as calibration prints for a new printer or filament.

**Still to test on the full part:** the −0.05 fit was picked on a short tongue. On the full 35 mm tongue the hook must still seat to the stop and come off by hand. If it doesn't, switch to the ribbed fit (above) and rebuild.

## Hardware, per hook

| | Hook clamp |
|---|---|
| Clamp bolts | 2 × ISO 4762 M4 × 30, A2 |
| Clamp nuts | 2 × M4 (7 AF × 3.2) |
| Lock | M3 × 12 + M3 nut |
| Tools | 3 mm hex key; 2.5 mm L-key |

- **Bolt length.** The bolt head bears at y 14.4 and the bolt ends at y −15.6: 0.5 mm past the nut, 0.1 mm past the rear face and 5.4 mm from the wall. The nut sits at y −15.1…−11.9 and engages over its full height.
- **Partial thread is fine.** An M4 × 30 to DIN 912 / ISO 4762 has about 20 mm of thread (b). From the tip that reaches y +4.4, 16.3 mm past the nut's front face. These are standard values, not measured on the delivered screws.
- **Tighten the clamp bolts snug only.** With 4.85 mm behind the slot, about **0.2 N·m is already near the printed-plastic limit**. The thinned web's nominal bending stress is 3.3× what it was before thinning, at the same preload (`clamp_front_depth_and_preload`: a section comparison, not a rating).
- **Lock tool: the 2.5 mm L-key, short arm in the screw.** Put the key's short (plain) arm up into the M3 × 12's socket; the long arm then lies level about 41 mm under the hook centre, pointing out into the room. Turn it in 60° strokes, holding it near its end. `integrate.py` checks exactly this for the Wera 950 SPKL (112 / 19 mm) at every published limit (`lock_l_key_fits_at_published_limits`). **Don't put the long ball-end arm in the screw:** 112 mm straight down runs into the wall clamp's cover at the B and C room limits (116.5 mm above it) and into the hook below on the same rod at 125 and 135 mm spacing; the check asserts that the shaft itself hits them. With the deep hook the shaft still hits the lower hook's tongue and plate under its lock, which the deep hook shares with `hook-j`; these negatives do not test the 10 mm extension. (At option A's lowest height it would pass in front of the bottom cap; nothing more is claimed.) The heights also keep 80 mm of straight access below the lock with a Ø14 handle, for putting the screw in and for a short driver; most precision drivers are longer than that. Snug only.
- **Nut pockets** (`scripts/nut_pocket.py`, shared with the band wall support and the rail): a 7.2 AF hex shaft with R0.5 corners, flats facing the bolt pair, from the back face to the roof; three R1.0 crush ribs on alternate flats whose tips grip a 7.0 AF nut by **0.5 mm a side** (0.39 on the smallest DIN nut, 6.78 AF) and hold it on the bolt axis over its full height; a 45° ramp at the start of each rib that centres the nut; the roof as its depth stop, with two stepped bridge layers above it (a hole-wide strip, then a hole-sized square); a 0.8 × 45° lead-in where the bolt comes in; at least 2.8 mm of plastic round each pocket. The first pocket (R0.4 ribs, 0.18 mm grip) printed loose in the band support: the nut slid back and tilted, and the bolt was hard to start. `nut-pocket-coupon` (1–4 notches = 0.3 / 0.5 / 0.8 / 1.1 mm grip) picks the production value, `NUT_GRIP`.

## Assembly

1. **Print and clean.** Print in the poses above. Remove only the listed supports; keep the crush ribs, the M3 lip, the dovetail stop and the flat bearing faces.
2. **Nuts, on the bench.** Drop each M4 nut into its rear-saddle pocket from the back face, put a clamp bolt through from the rod side, catch the nut on its tip and turn: the ramps centre it and the bolt pulls it over the crush ribs onto its roof. Take the bolt out. Press the M3 lock nut into the hook's tongue, past its lip. Turn each part over and shake it: no nut may fall out.
3. **Rear saddle.** With the rod on the wall: move the saddle in between two rods, 5 mm toward the wall, sideways behind your rod, then 5 mm forward onto it, parallel to the wall. It passes the wall with 0.5 mm (0.48 at the 10 mm gap in the integration check).
4. **Front.** Bring it on over the rod; insert both bolts from the front and tighten them evenly, **snug only**.
5. **Hook.** Lower it into the receiver until the tongue meets the stop. Insert the M3 × 12 from below, vertically, and tighten it gently with the L-key's short arm in the socket.
6. **Cover** (optional). Push it straight onto the front face, plugs into the bolt-head recesses, until it sits flat.

**To move a hook:** unload it, take the lock screw out, lift the hook 50 mm straight up (the cover can stay on), then move it out. Keep 50 mm of clear lift above a hook and 80 mm of straight access below its lock. To move a clamp, pull the cover straight forward, lift the hook out, undo both bolts and reverse step 3.

Where hooks may go on each wall mount (allowed heights, the room next to a wall clamp, the spacing on one rod) is in the [README](README.md), from `scripts/integrate.py`.

## Ring holder

![Ring holder on a hook clamp, with a stand-in pump barrel](drawings/accessories/hero-ring-holder.png)

The Ring holder holds one round item, **Ø23 to 40 mm**, that rests by a shoulder or a head on the ring's flat top: that is what carries the weight. The ring's grip alone is not proven to hold anything. The default, and the only size printed so far, is a floor pump's Ø35.1 mm barrel; **sizes under Ø35 mm are not print-tested** (below). The generator page makes it for any item in that range.

`scripts/ring_holder.py` builds one PETG part: `hook-j`'s dovetail tongue, 22 mm plate and captive M3 lock nut, rebuilt from the constants in `accessories.py` (read-only), plus a full-height C-ring (z −14…+23) that snaps round the pump's Ø35.1 mm barrel (the maintainer's measurement). The pump hangs by its head housing on the ring's flat top at z +23. A narrow neck with a slot either side lets the tapered arms (3.4 mm at the root, 2.0 at the throat) flex from about 12° off the back, and leaves the clamp's cover room to come 4 mm forward with the holder in place.

- **Fit.** The bore is **smaller** than the barrel, so the seated ring stays sprung round it and nothing wobbles: built at **RING_FIT −0.40**, bore Ø33.4 (0.85 mm preload a side), throat 27.1 mm, the C wrapping 257°. One number moves the whole inner contour. The first print (bore Ø35.5, 0.20 mm play a side) was "way too loose"; then all three slices of `ring-coupon` (8 mm tall, 1–3 notches = RING_FIT +0.20 / 0 / −0.20: bores Ø34.6 / 34.2 / 33.8) were too loose, the three-notch slice the closest. −0.40 is a full coupon step tighter; if it still feels loose, −0.50 is next. An 8 mm slice has 22 % of the full ring's forces, so it cannot calibrate the print offset: −0.40 passes every screen printed exactly to CAD.
- **Position.** At the maintainer's request the ring sits **30 mm farther out** than at first, unchanged: the barrel axis is 101.5 mm from the wall (71.5 before), the ring's front 120.1 mm (89 before), the holder 44.9 mm wide. A 6 mm full-height web carries it and stands on the bed along its whole length. `ring_holder_check.py` pins the ring to its saved geometry (commit 5b5641e), moved and not reshaped.
- **Print:** standing as installed (bed at z −14), no supports, PETG, 0.2 mm layers, 5 wall loops (the arms are then nearly all perimeters, so the snap strain runs along the lines), 40 % infill; tongue to the back and seam "Back".
- **Fit and use:** as a hook (slide it into the receiver, M3 × 12 from below). Mount the clamp centre at least *(floor to the head's underside, pump standing)* − 23 + 30 mm above the floor. Hang the pump with the thin tube and gauge toward you: push the barrel into the C (a firm push, about 30 N) until it clicks onto the back, then **lower the head gently onto both arms** (a hard drop onto one lip goes past the checked limit). To take it, lift 5 mm and pull straight out.
- **The clamp on the rod.** Hanging 2.5 kg (the estimated 2 kg pump + 25 %) gives 1.50× the moment of a 5 kg J hook at the lock line and 1.07× about the rod; set down (×2) 3.0× and 2.1×. The weak point is the clamp **turning** on the rod: about 17–34 N sideways on the pump can twist it. Tighten the two clamp bolts to a firm snug (about 0.2 N·m, never harder), set the pump down gently and pull it straight out, draw a pencil line across the clamp and the rod and check it after a day and after a week. If the clamp turns, take the pump down. At this reach the hook clamp's grip is untested, and there is no screw-fixed mount any more. Do not tighten past snug. The maintainer asked for the 30 mm move; the ~1.5× clamp load at rest is to be confirmed by his load test.
- **Checks** (`scripts/ring_holder_check.py`, 35 gates with negatives, `cad/accessories/ring-holder-checks.json`; the pump holder's 15 here, then the default STL's pinned bytes, the rule's record, and the item diameters below): the files are the current build; the preview record; support-free in its pose; the tongue, plate and lock identical to `hook-j`'s; the bore, preload and throat in spec (the coupon's −0.20 fit, found too loose, must fail); the ring unchanged from 5b5641e, only moved; the coupon slices; the snap strain (1.46 % worst against the 1.5 % screen) and the held strain (0.48 % against 0.5 %) over the barrel's tolerance, the print offset, friction 0–0.5 and off-centre entry; entry over the full catch range (push up to 79 N in the tightest case); no wobble when seated; hanging 2.5 kg, and ×2 set down, within the bending, interlayer-shear and bearing screens; the clamp-load budget (1.6× / 1.1× hanging, 3.1× set down; 40 mm farther out must fail); the web, plate, tongue and lock; the elastic tip sag (2 mm on both lips, 3 mm on one); clear of the clamp front, cover, rod, barrel and thin tube. Every strain and stress limit is a **screening limit** from the Bambu PETG Basic data sheet, not proven. The pump's 2 kg is an estimate (not yet weighed). The hanging pump's own envelope is not checked against neighbouring hooks.
- **Other items, Ø23 to 40 mm** (since 2026-11-28, the rule in [generator/README.md](generator/README.md#generic-holder-dimensions)): `ring_section` / `ring_design` give the ring's section for any item diameter, the same rule as the generator's. From Ø35 up it is the section above, exactly (the default part byte for byte); below Ø35 every dimension runs linearly to the study's Ø24 anchor (arms 2.5 → 1.65, throat R2.2, preload 0.46, opening 2.00, lips 5.65, height 42, reach 36.4), with its floors and the throat at least the tip + 0.5. `ring_holder_check.py` builds Ø23, 23.1, 25, 30 and 40 fresh and runs every screen at its own limit with the item's tolerance cases (35 gates in 10 processes, 14 s); at Ø23 frictionless pull-out is 8.30 N (limit 8), held strain 0.42 %, snap 1.37 %, push 57 N, sag 0.83 / 1.22 mm, bearing face 125 mm². Its negatives (Ø22.5, the study's Ø20 and Ø15, too much preload, too little opening, thin arms, too little height, too much reach, the throat under the tip + 0.5, the ring in the cover's path, the default section on a Ø25 ring, the guarded cover root, a stale rule record) each fail, and the default STL's bytes are pinned. **Nothing below Ø35 has been printed.**
- **Tests to do** (`ring-holder.json`): *hold*, the three-notch slice clamped on the barrel for 48 h, then still gripping without wobble or whitening; *hang*, the pump in the full holder for a week, then no wobble, no whitening at the arm roots or lips, the lips no lower than the ring top, the clamp not slipped or turned; *snap*, out and in 20 times with a firm push up to 3 mm off centre, no whitening or cracks.

## U holder

![U holder on a hook clamp with a tennis racket's outline, and alone in its print pose](drawings/accessories/u-holder.png)

`scripts/u_holder.py` builds a horizontal U collar for four tennis or squash rackets on the round M4 hook clamp. Behind the plate front the part is `hook-j`: the tongue with its −0.05 mm per flank press fit, the 22 × 4 plate, the lock bore and the captive M3 nut slot. A 22 mm neck runs forward to a pocket 70 mm wide and 100 mm deep, 15 mm tall, with two inward lips and a 40 mm opening facing straight into the room. The rackets hang head up, frames parallel to the wall, one behind another: push a handle in through the opening, slide it back and lower it; the throat rests on the two side rims where the pocket is 70 wide. The back wall and the rear corners are a 12 mm closed box section (two sealed cavities with 3 mm skins): the first version, with 6 mm walls, spread open under the rackets. 94 × 134 × 37 mm, 57 g of PETG. The generator page makes it in other sizes too, within the offered ranges ([generator/README.md](generator/README.md#generic-holder-dimensions)).

- **Print:** as the STL lies, the collar flat on the bed with the tongue bottom, no supports. PETG, 0.20 mm layers, 5 wall loops, **100 % infill** with the Rectilinear pattern (Bambu Studio refuses 100 % with the default Grid; the stiffness is computed for solid PETG), seam Back (on the tongue), no brim needed (add one if a corner lifts). Keep Elephant foot compensation at 0.15 mm. The two sealed cavities need nothing: the slicer prints round them; do not add a modifier that fills them. Optional: variable layer height on the top 4 mm for a smoother rim.
- **After printing:** break every bottom edge in front of the plate with a deburring tool, about 0.3 mm: the collar's walls, corners, lips and lip ends, inside and outside, and the neck's two sides. Press the M3 nut into the slot from the back, as for `hook-j`.
- **Fit:** exactly as `hook-j`: slide it down into the receiver, M3 × 12 from below with the L-key's short arm. Take the rackets out first: the key swings under the collar, where the handles hang. The clamp's cover still comes off with the holder in place: 4 mm straight forward, then down past the collar.
- **Placement:** the holder is 94 mm wide on the 90 mm rod pitch. Two holders on adjacent rods need their clamp centres at least 66 mm apart vertically (the collar plus the lower one's 50 mm lift-off); next to a J hook or a clamp on the adjacent rod at the same height it is clear.
- **Loads** (FE, nominal stresses, unprinted, no load rating): 2 squash and 2 tennis rackets (realistic), 4 tennis rackets (1.2 kg, the design load) and all 1.2 kg on the front frame, at friction 0.3 and 0, and twice that for a racket dropped in. Under the realistic load the 70 mm gap opens 0.92 mm (4.30 mm on the first version), the 40 mm opening 1.12 mm, and the collar droops 0.43 mm. With 1.2 kg at the front the clamp sees 1.09× (lock line) and 0.72× (rod axis) the moment of a 5 kg J hook.
- **Checks** (`scripts/u_holder_check.py`, 19 gates with negatives, `cad/accessories/u-holder-checks.json`): the files are the current build; one clean solid; the interface identical to `hook-j`'s; support-free in its pose; the pocket and opening; the racket clear of the part; the box section's skins; the saved FE results sealed and never reused for other inputs; the spreading at least 3× less than the first version's; the rims round, no sharp edge; the bed edges reachable, protected and deburred; the clamp cover's pull-off; the collar's stress, sustained and at twice the load; the clamp load against a 5 kg J hook; the clearance to neighbouring clamps and the lift-off; two holders on adjacent rods; the L-key below.

## Shelf bracket

![Shelf bracket A2 under a shelf board on two hook clamps on one dowel, and the top fork with the clamp cover fitted](drawings/accessories/shelf-bracket.png)

`scripts/shelf_bracket.py` builds the shelf bracket A2, its two fork adapters and their fit coupon; they are FreeCAD-only (the generator does not make them). The bracket is 150 × 174 × 12 mm: an arch with three ties, a flat shelf bearing and flat screw-head seats. It hangs on two round M4 hook clamps on one dowel, their centres 135 mm apart. The shelf board (200 mm deep and 18 mm thick in the checks) lies on it with its back against the dowels' fronts, 2 mm above the clamps' hardware.

- **Parts:** `shelf-bracket` (102 g), `shelf-adapter-top` (18 g), `shelf-adapter-bottom` (16 g), `shelf-fork-coupon` (46 g, once). Each adapter is `hook-j`'s tongue, plate and M3 lock (its −0.05 mm per flank fit unchanged) with a fork of two 5 mm cheeks that takes the bracket's 12 mm lug: 11.9 mm apart unloaded, 12 assembled; the assembled 22.0 mm clears the clamp cover's 22.6 mm opening by 0.3 mm a side.
- **Print:** the bracket flat (12 mm high), the adapters standing as installed, the coupon on its 4 mm base as arranged; all support-free.
- **Hardware per bracket:** 2 round M4 hook clamps (each clamp-rear, clamp-front, 2 M4 × 30, 2 M4 nuts); 4 DIN 912 M3 × 18 A2 and 4 M3 nuts (the forks); 2 M3 × 12 and 2 M3 nuts (the locks); 1 SPAX 4 × 40 and 1 SPAX 4 × 30 pan head T20 into the shelf, at the rear and at the front (14 and 12 mm in the wood).
- **Fork and nuts:** the two M3 × 18 bolts of each fork go into nuts hidden in pockets on the cheeks' inner faces and stop inside blind bores. Fork gap 11.9 mm (−0.05 mm a side on the 12 mm lug) and nut pockets with 0.15 mm grip a side: both the loosest variant of `shelf-fork-coupon` (gaps 11.9 / 11.5 / 11.1 / 10.7 / 10.3 mm, pockets 0.15 to 0.95 mm a side, notched 1–5; the coupon's forks have 0.35 mm pockets, as it was printed). The tighter forks were too tight.
- **The locks:** each adapter locks into its clamp as a hook, M3 × 12 from below. The L-key swings to either side of the lock; forward it is blocked.
- **The clamp covers, with the bracket in place:** the bottom cover pulls straight forward (4 mm releases its plugs). The top cover pulls 4 mm forward, drops 35 mm through the open back, then comes out 60 mm sideways; fitting it reverses this. Pulled straight out, it would hit the bracket.
- **Limits the checks state** (`scripts/shelf_bracket_check.py`, 30 gates with negatives, `cad/accessories/shelf-bracket-checks.json`; FE and analytical estimates for PETG at E = 2 GPa: design checks, not load tests; first print, no load rating): 5 kg spread, peak stress 3.5 MPa (at a screw bore) and the front 0.07 mm lower; 5 kg at the front edge, 4.8 MPa and 0.23 mm; 10 N sideways at the front, 2.3 mm and 4.7 MPa; the cheeks' M3 holes 3.4 MPa in bearing at a 70 N pull-out.

![The bracket's section and the top cover halfway down](drawings/accessories/shelf-bracket-details.png)

## Print poses

![All hook parts in their print poses](drawings/accessories/print-poses.png)

`accessories_check.py` gates zero support everywhere except the declared bridges (nut-pocket roofs, the stepped lock recess, the hook's nut slot), whose support regions are listed in `cad/accessories/checks.json`. The front's narrow rear legs need a brim. No 3MF is supplied.

## Rebuild and verification

```sh
FC=/Applications/FreeCAD.app/Contents/Resources/bin/python
$FC scripts/accessories.py          # cad/accessories/, print/accessories/
$FC scripts/accessories_check.py    # cad/accessories/checks.json
$FC scripts/accessories_render.py   # drawings/accessories/
$FC -B scripts/hook_shapes.py --render   # Horn and Soft J: STEP, STL, hook-shapes.json, hook-shapes.png
$FC -B scripts/hook_shapes_check.py      # cad/accessories/hook-shapes-checks.json
$FC -B scripts/ring_holder.py            # Ring holder: STEP, STL, ring-holder.json (--coupon: the ring coupon)
$FC -B scripts/ring_holder_check.py      # cad/accessories/ring-holder-checks.json
```

`accessories_check.py` runs 18 checks, each with its time printed (and kept in `out/records/`, not in the committed record; the deep scenes in `assembly_interference` measure only the pairs that involve the deep head; the rest are their parent scene's): printable solids and print poses, assembly interference, the rear saddle's way in at a 10 mm gap and 90 mm pitch, the M4 nut pocket (crush-rib grip, its wall, and the old loose pocket rejected), the full-height tongue's clearance, stop and lift-out, the lock's engagement, retention and tool access, the cover fit and removal, both coupons, the hook arm's root section and layer loading, zero support except declared bridges, the frozen dimensions, the preserved exports and the retired STLs, the thinned front's depth and preload, native editability, and the deep hook's interface, continuous lift, and strength: the root stress compared with the parent's (measured on its solid, scaled by the measured reach), with two weakened-root negatives, one caught by the root-area floor and one (a 0.1 mm shave that keeps the area) by that comparison, and an unsupported-shelf negative. The shared constants come from `scripts/params.py`; `accessories.py` refuses to be out of date with it.

## Remaining risks

- **No load rating.** Grip on the wood, rib denting, layer adhesion, creep and sustained load are untested.
- **The Horn's lip:** about 29–32 N pulling its lip top outward gives `hook-j`'s 5 kg root stress (`hook-j`'s lip: about 81 N). Pull a printed Horn's lip out by hand and with a hanging strap before trusting it with straps or handles that pull forward.
- **New shapes, unprinted:** Horn and Soft J have no load rating; the figures above are equal-stress comparisons with `hook-j`.
- **Creep test:** hang a known load on a printed `hook-j` and a printed `hook-j-deep` for days and watch the root and lip. About 3.9 kg on a deep hook gives the root stress of 5 kg on `hook-j` (equal stress, not a rating).
- **Ring holder:** a test print; the snap, the hold, the clamp turning on the rod under the pump, and the pump's real weight are untested.
- **Thin fronts:** 4.85 mm behind the slot. Snug only; check for cracks after the first tightening.
- **Press fit** on the full tongue (above).
- **Printed retainers:** whether the new nut pockets hold their nuts square and at depth (pick the grip on `nut-pocket-coupon`), whether the M3 lip holds the lock nut, and whether PLA-CF shaves or cracks them. A damaged retainer means a reprint.
- **Bridges:** the nut-pocket roofs, the stepped lock recess and the hook's nut slot need the coupon to pass.
- Integration clearances are nominal CAD, not printer tolerances.

## Retired

The full-face tile, the Peg and the Scoop heads, the M6 thin-nut anti-rotation key, the heat-set inserts in the heads and the old Ø46 tile clamp (front printed face down, M4 × 35 bolts) were replaced on 2026-10-28 by the integral J hook, its friction cover and the upright front; their files are not in the repository. `cad/accessories/archive/` holds only regression fixtures the checks compare against: the earlier shelf bracket and its adapters (`7806fdb-*`, `shelf_bracket_check.py`), the racket holder the U holder replaced (`cdad0bb-racket-holder.step`, `u_holder.py`), and two parts of an earlier hook version (`hooks-v5-r0-fit-coupon.step`, `hooks-v5-r1-clamp-front.step`, `accessories_check.py`).

On 2026-10-29 the M3 clamp versions (`clamp-rear-m3`, `clamp-front-m3`, `cover-m3`), the rectangular family (`clamp-rear-rect`, `clamp-front-rect`, `cover-rect` with their M3 versions, `hook-j-rect`, `hook-j-rect-deep` and the `-rect` new-shape hooks) and `ring-holder-rect` were dropped: one M4 hook clamp. `accessories_check.py` checks that their STLs are gone.
