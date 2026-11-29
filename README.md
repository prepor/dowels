# Dowel Wall Storage

A wall storage system you print yourself. Wooden dowels stand 10 mm off the wall on printed clamps, and one printed
hook clamp takes every hook and holder anywhere along a dowel, with no hole in the dowel. Every part is parametric CAD
built and checked by scripts. Nothing here is load-rated.

- **The website**, https://dowels.prepor.dev: the system in pencil drawings, and how it goes together.
- **The generator**, https://dowels.prepor.dev/generator/: the wall clamp, the rail, the hook clamp, the hooks and the
  Ring and U holders for your dowel's diameter as STL or STEP, and a whole wall as one zip, built in your browser. Its
  source is `generator/`; its library also builds frame A (option A) and the coupons, which the page does not offer.
  The shelf bracket (on two hook clamps), its two fork adapters and its fork coupon are FreeCAD-only
  (`scripts/shelf_bracket.py`). `print/` holds the FreeCAD models' parts as STLs, at Ø22.
- **Print and mount:** this README, from [Choose your build](#choose-your-build) to the
  [Shopping list](#shopping-list); every hook, both holders and the shelf bracket in detail in [ACCESSORIES.md](ACCESSORIES.md).
- **Build and check:** the FreeCAD models in [Rebuild and checks](#rebuild-and-checks); the generator and the
  website in [generator/README.md](generator/README.md); how to contribute in [CONTRIBUTING.md](CONTRIBUTING.md).

| Folder | What it holds |
|---|---|
| `cad/` | the FreeCAD models, their STEP files and the checks' records |
| `print/` | the parts, ready to print (STL) |
| `drawings/` | renders and installation drawings |
| `scripts/` | the FreeCAD producers, renderers and checks |
| `generator/` | the parametric generator (replicad) and the website's build |
| `web/` | the website's main page and its drawing pipeline |
| `references/` | sources and provenance |

The parts below say "rod" for the dowel. The default build: five vertical Ø22 wooden rods stand 10 mm off the wall,
90 mm apart, and printed J hooks clamp onto them without drilling them. You choose one of three ways to fix the rods to
the wall, the J hook's shape and reach, and graphite or warm-stone plastic. A Ring holder (a test print) hangs a floor
pump on the same hook clamp; it carries an item by a shoulder or head resting on its ring, and its sizes are in
[generator/README.md](generator/README.md#generic-holder-dimensions). The grip, splitting and seasonal figures here
assume pine, so check the grip on your wood; the design uses the OBI pine rods in the buying list.

**Status (2026-10-30):** The maintainer has printed the coupons (two for the hook dovetail and plugs, two for the rail joint, one for the ring) and first real parts: the Ring holder, a band support, clamps. Nothing is load-tested, and there is **no load rating**. Every check in this folder is geometry, not strength, grip or durability. What the prints showed: every fit printed looser than drawn, and the band support's first nut pocket let the nut slide back and tilt (hence the new pocket and its coupon); see [Calibration prints](#calibration-prints), [Option C](#option-c-rail-clamp) and the [Ring holder](#ring-holder-test-print).

![Whole wall with the typical set of hooks](drawings/hero-wall-accessories.png)

Contents: [Choose your build](#choose-your-build) · [Typical set](#the-typical-set-5-rods--7-hooks) · [Option A](#option-a-screw-through-the-rod) · [Option B](#option-b-band-wall-clamp) · [Option C](#option-c-rail-clamp) · [Hooks](#hooks) · [Ring holder](#ring-holder-test-print) · [Hook placement](#hook-placement-rules) · [Shopping](#shopping-list) · [Risks](#open-risks-and-tests-still-to-do) · [Rebuild](#rebuild-and-checks) · [History](#history)

## Choose your build

| Choice | Options | What it means |
|---|---|---|
| **Wall mount** | **A** screw through the rod (default) | Three small hidden stone supports per rod. One SPAX pan head 5 × 70 per support runs through the rod and the support into a wall plug. The rod is drilled on the bench through its own supports. End caps hide the rod ends; small dots cover the middle screws. |
| | **B** band wall clamp | Three 46 × 28 mm bands (R8 corners) per rod. Each is a wall support screwed to the wall under the rod, plus a slim front bolted over the rod. **No hole in the rod.** The rod is held by clamp grip only: untested, unrated. |
| | **C** rail clamp | As B, but each row's band supports are joined into one rail by a thin 14 × 6 mm web, printed in pieces of up to three rods with a hidden dovetail joint (−0.05 mm a side, the maintainer's coupon pick). Same fronts, covers, caps and hardware as B; no hole in the rod; grip only, untested, unrated. One row to line up instead of five separate supports. |
| **Hook mount** | Hook clamp, Ø46, M4 | Clamps onto the rod with two M4 bolts anywhere between the fixings, no holes. |
| **J hook** | 35 mm reach (default) / deep 45 mm | `hook-j-deep` has the same tongue, plate and lock with 10 mm more reach. About 3.9 kg on a deep hook gives the same root stress as 5 kg on `hook-j` (an equal-stress comparison, not a rating). |
| | Horn 35 / 45 mm, Soft J 35 / 45 / 55 mm | New shapes on `hook-j`'s own tongue, plate and lock (below). Unprinted, no load rating. |
| **Colour** | Graphite PLA-CF hooks on a stone frame (default) / all warm-stone PETG | The frame (option A) is warm-stone PETG. Wall-clamp colour (B, C) is open; the renders show graphite. |

Every clamp takes M4 bolts and captive M4 nuts; the hook lock stays one M3 × 12 into an M3 nut. (The round wall clamp, the M3 clamp versions and the rectangular hook clamp were dropped: see [History](#history).)

![Options: wall mounts A, B and C; hook clamp and deep hook, in graphite and in stone](drawings/options-board.png)

![In use: a tote and a towel on J hooks](drawings/in-use-closeup.png)

## The typical set: 5 rods + 7 hooks

The renders show option A with seven J hooks: all on hook clamps. Rod 1 is the right-hand rod seen from the room. The frame alone is 387 × 1515 mm; with this layout the end hooks overhang it to 406 mm, and the hooks stand 83 mm out from the wall (`cad/integration/layout.json`, measured on the placed CAD).

| Rod | Upper row | Lower row |
|---:|---|---|
| 1 | z 1330, hook clamp | |
| 2 | z 1240, hook clamp | z 600, hook clamp |
| 3 | z 1330, hook clamp | |
| 4 | z 1240, hook clamp | z 600, hook clamp |
| 5 | z 1330, hook clamp | |

Heights are hook-clamp centres above the rod bottoms. The per-hook hardware is under [Hooks](#hooks), the totals under [Shopping](#shopping-list).

## Option A: screw through the rod

![Whole wall, option A, no hooks](drawings/hero-wall-spines.png)

Each rod stands on three warm-stone PETG supports: an **END support** at the bottom and the top, and a **MIDDLE support** at mid-height. They are 18 mm wide and hide behind the rod. The bottom ledge carries the rod. The top ledge never touches it: a hidden **1–9 mm float** (5 nominal) takes the rod length (1498–1502 accepted) and placement error. **Ø27 × 33 end caps** click onto the END supports and hide the end grain and the end screws. An optional **Ø11 cover dot** fills each middle recess.

Drawings: [end detail](drawings/end-detail.png) · [middle fixing](drawings/middle-fixing.png) · [installation](drawings/installation-sequence.png) · [drilling how-to, one A3 sheet](drawings/drilling-howto.png) ([PDF](drawings/drilling-howto.pdf)) · [print poses](drawings/print-poses.png)

### Print (5 rods)

| File | Qty | Pose | Material |
|---|---:|---|---|
| `print/end-spine.stl` (END support) | 10 | Flat wall face on the bed, **100 % infill**; the printed Ø5.9 screw hole is vertical | Stone PETG |
| `print/middle-spine.stl` (MIDDLE support) | 5 | As above | Stone PETG |
| `print/cuff.stl` (end cap Ø27 × 33) | 10 | Closed end down: the visible end face is the first layer; no supports, no bridges | Stone PETG |
| `print/dot.stl` (cover dot Ø11, optional) | 5 | Flat side down, crown up | Stone PETG |
| `print/cb-depth-ring.stl` (counterbore depth ring Ø16 × 15) | 1 | On its end | PETG |

`check.py` measures zero shallow overhang on all five; the only flat bridges are the dot's 0.12 mm rib ends. No 3MF is supplied: slice the STLs as they lie.

### Hardware (5 rods)

| Item | Qty | Notes |
|---|---:|---|
| Pine rod Ø22 × 2400 (OBI Döllken), cut to 1500 | 5 | Ø21.8–22.2, out-of-round ≤ 0.2, straight; no knots at the three hole positions |
| SPAX pan head (Halbrundkopf) 5 × 70, T20, WIROX | 15 | **Sort on arrival** with calipers: keep heads **≤ Ø10.0** (the ETA allows Ø9.3–10.5) and threads **≤ 5.1** over the crests |
| fischer DuoPower 6 × 30 | 15 | Flush in a Ø6 × 50 wall hole |
| tesa Powerbond Indoor 19 mm × 1.1 mm | 15 pieces of 18 mm | One flat on each support's back (see *Why the tape stays*) |
| Masking tape | a roll | Holds the supports on the rod while you drill |
| Tools | | Ø6 brad-point drill; Ø6 masonry drill; counterbore DIN 373 11 × 5 (FORMAT) with a DIN 705 A 8 collar; calipers; T20 bit; spirit level; tape measure |

### Installation (option A)

There is **no drilling jig**: each support's printed Ø5.9 hole guides the Ø6 drill through its own rod. The supports are the template.

![Installation sequence, option A](drawings/installation-sequence.png)

1. **Lay out on the bench.** Supports on their flat backs. Lay the rod in their cradles: the rod end on the bottom support's ledge; the middle support at its mark (its hole 750 mm above the rod bottom); the top support with a few millimetres (5 nominal) between its ledge and the rod end. Hold each support to the rod with masking tape.
2. **Turn it over and drill.** Crown down on a scrap board, supports' backs up. Drill Ø6 from the back through each support's hole and straight through the rod, keeping the drill square to the support's back. The brad-point reams the printed Ø5.9 hole to its own size on the way. Number each support and its rod.
3. **Counterbore from the front.** Crown up again. Cut the Ø11 × 6.5 recess with the FORMAT DIN 373 11 × 5 counterbore, its Ø5 pilot in the new hole. Depth: put the printed ring on the crown; set the DIN 705 collar on the bench with the cutter face flush with the ring's lower face, then slide the collar 6.5 mm **away** from the cutter, so collar face to cutter face is **21.5 mm**. Cut until the collar meets the ring.
4. **Mark the wall.** Hold the rod with its supports against the wall, level and measured (90 mm between rods). Push the drill through each hole and turn it by hand: its spur marks the wall.
5. **Drill and plug.** Ø6 masonry drill, 50 mm deep, square to the wall. Set the DuoPower plugs flush.
6. **Tape and hang.** Stick one 18 mm piece of mounting tape flat on each support's back, pierced at the hole. Start a 5 × 70 through the bottom and the top holes into their plugs, so the supports land on their plugs, and press the supports onto the wall.
7. **Screw: bottom, top, middle.** Drive each screw until its head is about 2 mm above the crown. Stop, **aim the head**: lean the driver until the gap round the head is even, then drive it home slowly until snug. If it catches the rim, back out a turn and re-centre. Peel the masking tape.
8. **Caps and dots.** Slide each end cap along the rod until its end wall stops on the ledge. Press in the middle dots if used, crown in line with the rod.

**If a screw binds** (the rod hole and the support hole do not line up well enough), open that rod and support hole to Ø6.5–7 mm. The head still sits on the recess floor.

**Removing a rod:** pull both caps off along the rod (31 mm of travel; keep 35 mm free beyond each cap), prise the middle dot out at its rim, unscrew the three screws and lift the rod off. The supports stay taped over their plugs. Refit into the same holes. No torque has been tested: snug, not hard.

### How the joint works

![Middle fixing](drawings/middle-fixing.png)

The stack along the screw (y = distance from the wall, nominal):

| y (mm) | |
|---:|---|
| 32.0 | Rod crown |
| 28.9 | Top of the screw head: 1.6 mm below the lowest point of the recess rim |
| 25.5 | Recess floor: the head's flat underside bears here |
| 25.5 → 10.0 | 15.5 mm of wood (Ø6 clearance hole) |
| 10.0 → 9.6 | 0.4 mm relief between rod and cradle (the seat lands at ±30° carry the rod) |
| 9.6 → 0.5 | PETG support, printed solid, flat back; Ø6 hole (printed Ø5.9, drilled out) |
| 0.5 → 0 | Mounting tape, 1.1 mm, clamped to 0.5 in the model |
| 0 → −30 | Plug, flush; screw tip at −44.5 in a 50 mm hole |

- **Length.** The fixture is 25.5 mm, so fischer's rule asks for ≥ 25.5 + 30 + 5 = 60.5 mm under the head: the 5 × 70 passes with 9.5 to spare.
- **Both holes are clearance holes** (≥ Ø5.97 against a thread ≤ 5.1), so the head clamps rod and support onto the wall. The thread (61 mm) ends inside the rod hole.
- **Alignment.** Drilled through the support's own hole, the rod hole may sit up to **0.67 mm** off it in the worst case (design values: the drill's play in the 9.6 mm bore, drill wander through pine, rod re-seating; typical 0.20). The joint tolerates **0.725**: the screw still passes (up to 0.75) and the top cap still hides the recess.
- **The head does not centre itself; you aim it.** A sorted head centred in the Ø11 recess shows 0.5 mm all round. It clears the recess wall in every corner only while the rod hole sits within 0.17 mm of the support hole. In the worst stacked corner the aimed head shaves up to **0.49 mm** of wood off one side of the recess. Left to itself, with the driver leaning, a head can land up to 1.5 mm outside the rim, on the crown: hence step 7.
- **Tilt.** The largest tilt any allowed screw line has is 2.7°. The head then lands on one edge first; its top is still **0.11 mm** below the lowest rim point in the worst case (1.6 nominal). Whether tightening pulls it flat is untested.
- **Cover dot.** Flush only in nominal, centred geometry. In the worst case its crown stands up to **1.45 mm** proud at one edge and 0.32 mm low at the other, and its shortest rib reaches only 0.22 mm of wall (0.3 designed), so it may sit loose. Cosmetic.

**Why the tape stays.** The support is 0.5 mm thinner than the 10 mm gap, so the tape is part of the geometry: with it clamped to 0.5 mm the rod back sits 10 mm off the wall. The hook clamps' rear saddle passes between rod and wall with only 0.48 mm at 10 mm; over the tape's assumed range (0.3–1.1 mm: rod gap 9.8–10.6) it keeps 0.28–1.08. Without tape the rod would sit at 9.5 and the saddle would hit the wall. It also holds each support over its plug while you screw. It goes on only after the wall is drilled (step 6), so it never sticks the supports to the wall while you mark.

![End detail](drawings/end-detail.png)

## Option B: band wall clamp

![Option B preview](drawings/wall-clamp/band-preview.png)

The hook clamp's rear saddle, grown to fill the 10 mm gap and given a **46 × 28 mm band** outline (R8 corners), becomes a **wall support**. One SPAX pan head 5 × 50 under the rod screws it to the wall, through 5.25 mm of PETG, into a DuoPower 6 × 30. A **slim front** without slot or lock closes it over the rod with two M4 × 20 into captive nuts. There is no hole in the rod. Three identical clamps per rod, at **z 20 / 750 / 1480** (the rod ends stand 6 mm past the end bands). The bottom-support variant with a seat was dropped (the maintainer, 2026-10-28): **the rod is held by clamp grip alone**.

The band is 28 mm tall in front of the rod, where the dropped round drum was 46. So its crown section is 1.64× more stressed and more flexible than the drum's, the saddle and rib pressure on the wood is 1.64× higher, and the single-screw support rocks on a 28 mm footprint. The grip (friction) is the same. Tighten snug, and crush-test a printed band front before use.

### Print (5 rods)

| File | Qty | Pose | Material |
|---|---:|---|---|
| `print/wall-clamp/nut-pocket-coupon.stl` | 1, first | Wall face (the notched feet) on the bed, no supports. About 28 min (below) | PETG |
| `print/wall-clamp/band-support.stl` | 15 | Wall face on the bed. Support-free except the nut-pocket roofs, a two-layer stepped bridge (qualify on the first print) | PETG |
| `print/wall-clamp/band-front.stl` | 15 | Upright on its flat, with 45° run-outs at the two bed corners; no bridges | PLA-CF graphite or stone PETG |
| `print/wall-clamp/band-cover.stl` (optional) | 15 | Face down | as the front |
| `print/wall-clamp/band-cap.stl` (optional; top end only) | 5 | Closed end down | as the front |

**The nut pocket and its coupon.** Every captive M4 nut (in the band support, the rail pieces of option C and the hook clamp's rear saddle) sits in one shared pocket, `scripts/nut_pocket.py`: a 7.2 AF hex shaft with R0.5 corners, three R1.0 crush ribs that grip a 7.0 AF nut by **0.5 mm a side** and hold it on the bolt axis, 45° ramps that centre the nut on its way in, a roof that is its depth stop (two stepped bridge layers above it), and a 0.8 × 45° lead-in on the bolt hole. The first band support's pocket (ribs with 0.18 mm grip) printed loose: the nut slid back toward the wall and tilted, and the bolt was hard to start. `nut-pocket-coupon` prints the new pocket four times with notched feet: **1, 2, 3, 4 notches = 0.3 / 0.5 / 0.8 / 1.1 mm grip a side**; 2 notches is production. Test each one: pull an M4 nut in with an M4 × 20 (the bench step below), take the bolt out, shake it upside down (the nut must stay), then start the bolt again by hand. The pick becomes `NUT_GRIP` in `scripts/nut_pocket.py`, one number for every part. Print time, by the Bambu Studio 02.08 CLI estimate: 22 min printing, 28 min in all with the start sequence, 5.5 g (H2S 0.4 nozzle, 0.20 mm Standard, Bambu PETG Basic: the system presets with their inherited settings and include templates).

### Hardware (5 rods)

| Item | Qty |
|---|---:|
| SPAX pan head 5 × 50, T20, WIROX (art. 0201010500503) | 15 |
| fischer DuoPower 6 × 30 | 15 |
| ISO 4762 M4 × 20 A2 + M4 nut | 30 + 30 |
| Tools: Ø6 masonry drill, T20 bit, 3 mm hex key, spirit level, a **0.5 mm feeler** (narrow, or bent to reach under the head) | |

**SPAX 5 × 50 head.** The check runs the whole ETA head range: a Ø10.5 × 3.4 head, tilted 3°, with the floor printed 0.15 high, a Ø22.2 rod and the head shifted ±0.3 in its hole, still clears the seated rod by **0.355 mm** (gate 0.3). The Ø11.5 recess takes Ø10.5 with 0.5 all round. So no sorting is needed for option B or C (C's supports are the band support), but **reject any head over Ø10.5 or over 3.4 mm high** (calipers, a few per pack). The 5 × 50 passes fischer's rule: 5.25 + 30 + 5 = 40.25 mm.

### Installation (option B)

![Installing option B](drawings/wall-clamp/band-install.png)

1. **Nuts, on the bench.** Drop each M4 nut into its shaft from the support's wall face, put an M4 × 20 through from the front face, catch the nut on its tip and turn: the ramps centre it and the bolt pulls it over the crush ribs onto its roof. Take the bolt out and shake the support upside down: the nuts must stay.
2. **Top support first.** Drill its Ø6 × 50 hole square to the wall (aim within ~3°), plug flush, screw it on by hand. Mark the middle **730 mm** and the bottom **1460 mm** below it (±2 mm), plumb with a level. Drill, plug and screw those two.
3. **Check every head.** A narrow or bent **0.5 mm feeler must not slide under the screw head anywhere** round its rim. Prove the blade first on a deliberately lifted head; a rim the blade cannot reach is not a pass. If it goes in, re-seat or re-drill that hole. (The feeler is a direct clearance check: rim gap < 0.5 keeps the head at least 0.40 mm from the worst rod back. It does not prove the 3° tilt.)
4. **Rod in, fronts on.** Hold the rod with its top 2–10 mm (6 nominal) above the top band. Put each front over the rod, two bolts each. Tighten the top and the bottom clamp alternately, then the middle. **Snug only**: about 0.25 N·m is an estimate, not a target.
5. **Covers and cap.** Press each cover on, notch down, until its back sits on the front. The cap goes on the top end only.
6. **Pull-down test before loading.** Hang a known load on the rod for a set time; mark the rod at each clamp; write down the load, the time and any slip. If a rod slips, retighten that clamp.

The grip is an estimate only: per clamp 4·μ·F, about 125 N at a snug 0.1 N·m and 310 N at 0.25 N·m (μ 0.25, K 0.2), not a rating. PETG or PLA-CF creep and seasonal changes in the wood (0.15–0.2 mm diameter assumed for pine) can relax the preload, and then nothing catches the rod. Re-snug seasonally.

## Option C: rail clamp

![Option C: the five-rod wall on three rails](drawings/rail-clamp/rail-wall.png)

Option B with the band supports of each row joined into one rail. At every rod the rail **is** the band support: the saddle with its crossed ribs, the two captive M4 nut pockets and the SPAX 5 × 50 recess under the rod. Between the rods runs a thin web, 14 mm tall and 6 mm deep, with an R3 cove into each support and a 1.6 mm V-groove in every gap. For the printer bed each row is split between rods into pieces of at most three rods: for five rods `rail-e2k` (rods 1–2) and `rail-s3e` (rods 3–5). A hidden flat-flanked dovetail in the back of the web joins them, and the seam is one of the V-grooves. The band fronts, covers and caps of option B fit unchanged, with the same hardware. Rows at **z 20 / 750 / 1480**, as B. There is no hole in the rod: the rods are held by clamp grip alone (untested, unrated).

![Thin web (default) or the full band all along](drawings/rail-clamp/rail-section-compare.png)

### Print (5 rods)

| File | Qty | Pose | Material |
|---|---:|---|---|
| `print/wall-clamp/nut-pocket-coupon.stl` | 1, first | The nut-pocket coupon of option B (print it once for B, C or the hook clamps) | PETG |
| `print/rail-clamp/rail-key-coupon.stl` | 1, first | Wall face on the bed; four short joint pairs and, on the design pair, one full band support | PETG |
| `print/rail-clamp/rail-e2k.stl` (rods 1–2, 163 mm) | 3 | Wall face on the bed, no supports. The only bridges are the band support's stepped nut-pocket roofs | PETG |
| `print/rail-clamp/rail-s3e.stl` (rods 3–5, 248 mm) | 3 | As rail-e2k, plus the socket roof (9.7 mm), the one other bridge | PETG |
| `print/wall-clamp/band-front.stl` | 15 | As option B | PLA-CF graphite or stone PETG |
| `print/wall-clamp/band-cover.stl` (optional) | 15 | As option B | as the front |
| `print/wall-clamp/band-cap.stl` (optional; top end only) | 5 | As option B | as the front |

**Joint coupons (maintainer's results).** The first coupon had a round-knob joint at 0.10 / 0.15 / 0.20 mm: every fit printed loose, so the joint became a flat-flanked dovetail. `rail-key-coupon` holds four dovetail pairs at flank fits 0.00 / −0.05 / −0.10 / 0.00 with crush ribs (1–4 notches); **the maintainer chose the two-notch pair, −0.05 mm a side**, which is the design fit the rail pieces are built with (the same as the hooks' dovetail). Reprint the coupon only for a new printer or filament. On the −0.05 pair, which ends in a full band support, a 177 g weight on a string through the SPAX hole gives the moment of a whole `rail-s3e` hanging on its joint (568 g for three times that).

### Hardware (5 rods)

The same as option B: 15 SPAX pan head 5 × 50 + 15 fischer DuoPower 6 × 30, and 30 M4 × 20 + 30 M4 nuts. Tools: Ø6 masonry drill, T20 bit, 3 mm hex key, a plumb line (a string and a weight), a spirit level, a tape measure, and the 0.5 mm feeler.

### Installation (option C)

1. **Bench.** The nuts as option B, step 1: drop each M4 nut into its shaft from the rail's wall face, catch it on an M4 × 20 from the front face and turn it onto its roof; bolt out, shake: the nuts stay. Dry-fit the pieces of each row on their dovetails.
2. **Lines on the wall.** A plumb line at rod 1; a level line for each row; a tape measure between the rows (row centres 730 mm apart, as B). Each row must sit **within ±1 mm of the plumb line at its first rod**, so that no two rows differ by more than 2 mm across the wall at any rod. It must also be **±3 mm in height** from its tape mark and **level within 1 mm** over its length. (By the review's estimate, 2 mm across the wall bends a Ø22 wooden rod held at both ends with about 14 N using pine stiffness; other species vary; a height error bends nothing.)
3. **First piece of a row.** Hold it on its lines and mark its holes through its Ø5.5 holes (a pencil, or a Ø5 bit turned by hand). Take it away and drill in the open wall: Ø6 × 50, square to the wall (within about 3°), plugs flush. Screw it on.
4. **Next piece.** Push it straight onto the wall over the previous piece's dovetail; it hangs there. **Hold its far end on the line while you mark its holes:** on a loose joint it turns down (about 3 mm at its far end on a +0.05 fit; on a +0.20 fit it keeps turning). Pull it off forward (the first piece stays), drill in the open wall, plug, refit it over the dovetail and screw it on.
5. **Every rod, as a band support.** A 0.5 mm feeler must not slide under the SPAX head anywhere round its rim; if it does, re-seat or re-drill that hole.
6. **Rods, fronts, covers, caps:** as option B, steps 4–6, including the pull-down test before loading.

Each clamp's force loop (bolts, captive nuts, saddle, rod, front) closes inside its own support; it does not rely on the web or the joint. To take one rod out, remove its cap, covers, six bolts and three fronts; nothing else moves.

## Hooks

Every hook is a **hook clamp** (Ø46, two M4 bolts) plus one **integral J hook**: a 22 mm plate, a full-height dovetail tongue and a 35 mm reach (45 mm on the deep hooks) with a 9 mm arm floor. It drops into the clamp front's receiver from above and is locked by one hidden M3 × 12 from below. An optional friction **cover** hides the clamp bolts; it pushes on and pulls off straight forward, and the hook lifts out through its open top with the cover in place. Details, fits and print notes: [ACCESSORIES.md](ACCESSORIES.md).

![J hook on a hook clamp](drawings/accessories/hero-hook-j.png)

### Print, per hook

| Hook mount | Files (`print/accessories/`) | Pose |
|---|---|---|
| Hook clamp | `clamp-rear`, `clamp-front`, `cover`, `hook-j` | rear: back face down; front: **upright on its 24 mm flat with a brim**; cover: face down; hook: upright |
| Deep hook (45 mm) | `hook-j-deep` instead of `hook-j`, on the hook clamp | upright, as `hook-j` |
| Horn / Soft J | `hook-horn-35`, `hook-horn-45`, `hook-soft-35`, `hook-soft-45` or `hook-soft-55` instead of `hook-j` | PETG, standing as it hangs, no supports (below) |

Graphite PLA-CF (default) or warm-stone PETG. Print the calibration coupons first (`fit-coupon-2`, and `nut-pocket-coupon` from option B for the rear saddle's nut pockets).

**Deep hooks.** `hook-j-deep` extends only the straight arm floor by 10 mm. The tongue, plate, lock, the 22 × 9 mm arm, the R10 root and the R3 lip are unchanged, so every fit and lock datum is the same. Its front face is 93 mm from the wall on a clamp, against 83 mm for `hook-j`. The root section is measured identical to `hook-j`'s, so the root stress rises with the reach: **about 3.9 kg on a deep hook gives the same nominal root stress as 5 kg on `hook-j`** (5.54 against 4.31 MPa at 5 kg; an equal-stress comparison, not a rating). `integrate.py` checks the deep head at every published height limit on all three wall mounts, at 125 and 135 mm spacing in every mix with the 35 mm hook, beside same-height neighbours and clear of the end caps' service paths, so the placement rules below apply to them unchanged.

**New shapes: Horn and Soft J** (`scripts/hook_shapes.py`, the maintainer's two picks from a set of concepts). Behind the plate front each one is `hook-j.step` exactly as saved, so the fit, the cover, the lift-off and the lock are `hook-j`'s and the same mounts and hardware apply. **Horn** leaves the plate high in one concave sweep and tapers to a slim round lip (35 or 45 mm reach); **Soft J** is `hook-j`'s footprint rounded and tapered 22 → 19 mm with a round tip (35, 45 or 55 mm). Equal-stress comparisons with `hook-j` at 5 kg, not ratings: the load that gives `hook-j`'s 5 kg root stress is **5.0 kg** on the 35 mm ones, **3.9 kg** on the 45 mm ones and **3.2 kg** on the 55 mm Soft J. Along the arm (in the layers) the Horns and the 55 mm Soft J come out lower: 4.0 / 2.9 kg and 2.8 kg (the table is in ACCESSORIES.md). **To test: the Horn's slim lip.** About 29–32 N pulling its lip top out into the room gives `hook-j`'s 5 kg root stress, against about 81 N on `hook-j`'s lip. Print in PETG as the STL lies, standing as it hangs, no supports, 0.2 mm layers, 4 wall loops, 40 % infill, seam "Back"; press the M3 nut in from the back. `hook_shapes_check.py` gates the files, solid, interface, print pose, strength, lip and clearances; `integrate.py` checks every new head at every published height limit on all three wall mounts, at 125 and 135 mm on one rod in every mix with `hook-j`, and with the L-key, so the placement rules below apply unchanged.

![Horn and Soft J next to hook-j, unprinted](drawings/accessories/hook-shapes.png)

### Hardware, per hook

| Hook mount | Clamp bolts | Nuts | Lock | Other |
|---|---|---|---|---|
| Hook clamp | 2 × ISO 4762 **M4 × 30** | 2 × M4 + 1 × M3 | 1 × M3 × 12 | |

- **M4 × 30 with a partial thread** (DIN 912: b ≈ 20 mm) fits. The bolt bears 14.4 mm in front of the rod axis and ends 15.6 mm behind it; the nut sits 15.1–11.9 mm behind it. So the thread reaches 4.4 mm in front of the axis, **16.3 mm past the nut's front face**, and the nut engages over its full height (3.2 mm). It is not in the DSM kit.
- **Nuts into the rear saddle, on the bench:** drop each M4 nut into its pocket from the saddle's back face, put a clamp bolt through from the rod side, catch the nut and turn: the bolt pulls it over the three crush ribs onto its roof. Take the bolt out and shake the saddle: the nuts stay. It is the same pocket as in the band support (option B), so the same coupon sets its grip.
- **Tighten the clamp bolts snug only.** The thinned front has 4.85 mm of plastic behind the slot: about 0.2 N·m is already near the printed-plastic limit.
- **The lock:** M3 × 12 from below into the M3 nut in the hook's tongue. Tool: the 2.5 mm L-key with its **short arm in the screw**; the long arm then lies level about 41 mm under the hook centre, out into the room, and you turn it in 60° strokes. `integrate.py` checks this for the Wera 950 SPKL (112 / 19 mm) at every published height and spacing limit. **Don't put the long ball-end arm in the screw:** 112 mm straight down runs into the wall clamp's cover at the B and C room limits, and into the hook below on the same rod at 125 and 135 mm spacing (both checked). The heights also keep 80 mm of straight access with a Ø14 handle below the lock, for putting the screw in or a driver no longer than that. Snug only.

### Fits (maintainer's coupon results)

- **Dovetail:** −0.05 mm per flank, a press fit: the three-notch pair of `fit-coupon-2`, the maintainer's choice for the first real hook. The fallback is the ribbed exact-size four-notch pair (0.15 mm ramped crush ribs), one number in `scripts/accessories.py` (`HOOK_FLANK_CLEARANCE = 0.0`): switch if the full 35 mm tongue won't seat, or won't come off by hand.
- **Cover plugs:** 0.25 mm rib crush, the maintainer's choice from `fit-coupon-2`.
- **Nut pockets:** 0.5 mm crush-rib grip a side, the design value until the maintainer picks from `nut-pocket-coupon` (option B).

### Calibration prints

| File | What | Result |
|---|---|---|
| `print/accessories/fit-coupon.stl` | 11 specimens: three tongues at 0.10 / 0.15 / 0.20 mm flank clearance, nut and lock bridges, three cover plugs at 0.05 / 0.15 / 0.25 mm crush | All three dovetail pairs too loose, the cover plugs too loose: coupon 2 was made tighter |
| `print/accessories/fit-coupon-2.stl` | 12 specimens: four short dovetail pairs (1 notch +0.05, 2 notches 0.00, 3 notches −0.05, 4 notches 0.00 with two 0.15 mm ribs), three plugs at 0.25 / 0.35 / 0.45 mm, one socket | The three-notch pair (−0.05 press fit) for the first real hook, the ribbed four-notch pair as the fallback; the 0.25 mm plug |
| `print/wall-clamp/nut-pocket-coupon.stl` | The M4 nut pocket four times, 1–4 notches = 0.3 / 0.5 / 0.8 / 1.1 mm crush-rib grip a side (2 notches is production) | Not printed yet: the pick sets `NUT_GRIP` for the band support, the rail and the rear saddle |
| `print/accessories/ring-coupon.stl` | Three 8 mm slices of the ring-holder ring, 1–3 notches = RING_FIT +0.20 / 0 / −0.20 mm a side | All three too loose, the three-notch slice the closest: the holder is now built at −0.40 (below). Kept as the record |

## Ring holder (test print)

![Ring holder on a hook clamp, with a stand-in pump barrel](drawings/accessories/hero-ring-holder.png)

A hanging holder for a floor pump, on the hook clamp. One PETG part, `print/accessories/ring-holder.stl`: `hook-j`'s tongue, plate and captive M3 lock nut, plus a C-ring that snaps round the pump's **Ø35.1 mm barrel** (measured). The pump **hangs by its head housing** on the ring's flat top; the thin second tube and the gauge face the room, in the open mouth of the C. The straight-topped version went with the rectangular clamps. It is a test print the maintainer is evaluating.

- **The ring hugs the barrel.** The first print (bore Ø35.5, 0.20 mm play a side) was "way too loose", and so were all three slices of `ring-coupon` (RING_FIT +0.20 / 0 / −0.20 mm a side; the −0.20 slice the closest). So the holder is built at **RING_FIT −0.40**: a **Ø33.4 bore** on the Ø35.1 barrel, which keeps the seated ring sprung round it (0.85 mm preload a side), and a 27.1 mm throat. If it still feels loose, −0.50 is the next step: one number, `RING_FIT` in `scripts/ring_holder.py`.
- **30 mm farther out**, at the maintainer's request: the barrel axis is **101.5 mm from the wall** (71.5 before) and the ring's front **120.1 mm** (89 before). The ring itself is unchanged, only moved; a 6 mm full-height web carries it, standing on the bed along its whole length.
- **Print:** standing as installed (the tongue, plate and ring all start on the bed), no supports. PETG, 0.2 mm layers, **5 wall loops** (the 2.0–3.4 mm arms are then nearly all perimeters), 40 % infill. Turn it so the tongue faces the back and set the seam to "Back": the seam then sits on the tongue's back face, never in the bore. Press the M3 nut into the tongue as for `hook-j`.
- **Fit it** like a hook: slide it down into the clamp front's receiver and lock it with the M3 × 12 from below.
- **Mounting height:** the clamp centre must sit at least *(floor to the underside of the pump's head, pump standing)* − 23 + 30 mm above the floor, so the hanging foot clears the floor by 30 mm.
- **Other items, Ø23 to 40 mm (since 2026-11-28).** The generator page makes the Ring holder for any round item from **Ø23 to 40 mm** with a shoulder or head that rests on the ring. Below Ø35 the ring scales with the item by one rule (the same in `scripts/ring_holder.py` and the generator): thinner arms, less preload and opening, a taller ring (42.5 mm at Ø23) mounted closer (reach 34.9 mm at Ø23); there its height and reach are the rule's, not adjustable. The default part, and every size from Ø35 to 40, is unchanged. Every CAD screen of the pump holder holds at Ø23 with the same limits and tolerance cases (the binding one: 8.3 N of frictionless pull-out against 8 N); Ø22.5 fails it. **Nothing below Ø35 has been printed**, and grip alone carries no weight at any size: the item must rest on the ring. See [generator/README.md](generator/README.md#generic-holder-dimensions) and the rule in [generator/README.md](generator/README.md#generic-holder-dimensions).
- **Hang the pump:** thin tube and gauge toward you, the head just above the ring. Push the barrel into the C (a firm push, about 30 N) until it clicks onto the back, then **lower the head gently onto both arms**; a hard drop onto one lip goes past the checked limit. To take it, lift it 5 mm and pull it straight out. The clamp's cover can stay: it comes 4 mm forward and then slides down past the ring.
- **Watch the clamp turning on the rod.** With the ring 30 mm farther out the pump loads the clamp harder: hanging 2.5 kg gives **1.50×** the moment of a 5 kg J hook at the lock line and **1.07×** about the rod, and setting it down (twice that weight) **3.0×** at the lock line. The weak point is the clamp **turning** on the rod: about 17–34 N sideways on the pump can twist it. So tighten the two clamp bolts to a firm snug (about 0.2 N·m, never harder: the front is thin), set the pump down gently and pull it straight out, draw a pencil line across the clamp and the rod, and check it after a day and after a week. If the clamp turns, take the pump down. At this reach the hook clamp's grip is untested, and there is no screw-fixed mount any more. Do not tighten past snug.
- **Checked (`ring_holder_check.py`, the pump holder's 15 gates of its 35, each with negatives; the other 20: the default STL's pinned bytes, the rule's record, the item diameters Ø23 to 40 and their negatives):** the files are the current build; support-free as it lies; the interface identical to `hook-j`; the bore and throat in spec, and the ring the saved one, only moved 30 mm; the coupon slices; the snap strain on the measured arm section within the 1.5 % screening limit (1.46 % worst) and the held strain within 0.5 % (0.48 %) over the barrel's tolerance, print error, friction 0–0.5 and off-centre entry; entry over the whole catch range (up to about 79 N push in the tightest case); no wobble when seated; hanging 2.5 kg, and twice that when set down, within the bending, shear and bearing limits; the clamp-load budget (1.6× and 1.1× hanging, 3.1× set down); the web, plate, tongue and lock; the tip sag (2 mm on both lips, 3 mm on one); clear of the clamp front, cover, rod, barrel and thin tube. The strain and stress limits are **screening limits** from the PETG data sheet, not proven, and the pump's 2 kg is an estimate (not weighed). The maintainer asked for the 30 mm move; the clamp load of about 1.5× a 5 kg J hook at rest is to be confirmed by his load test.
- **Tests to do:** *hold*, the −0.20 coupon slice clamped on the barrel for 48 h, then still gripping without wobble or whitening; *hang*, the pump in the full holder for a week, then no wobble, no whitening at the arm roots or lips, the lips no lower than the ring top and the clamp not slipped or turned; *snap*, out and in 20 times with a firm push up to 3 mm off centre, without whitening or cracks.
- **Not checked:** the hanging pump itself. `integrate.py` has no envelope for it, so keep the rod below the holder free of hooks and wall clamps over the pump's length.

## Hook placement rules

`scripts/integrate.py` places hooks on the real frame and checks every part and service path (the straight lock access below the hook and the L-key's swing, the hook's 50 mm lift, the cover's and the front's forward removal, the bolt drivers, the rear saddle's way in behind the rod). Heights are hook-clamp centres above the rod bottoms. These are CAD limits: at each edge a clearance reaches zero. **Keep about 10 mm inside them.**

| Wall mount | Hook mount | Lower window (z) | Upper window (z) |
|---|---|---|---|
| A | Hook clamp | 130.5–707 | 792.5–1441.5 |
| B | Hook clamp | 136.5–662.5 | 866.5–1392.5 |
| C | Hook clamp | 136.5–662.5 | 866.5–1392.5 |

The rail's windows (C) are computed on the rail frame and come out the same as B's for the hook clamp: the rail is the band support at every rod, and its web sits at the row heights, where no window reaches. The deep hooks and the new shapes (Horn, Soft J) have the same windows on every wall mount.

- **Next to a wall clamp (B, C)**, centre to centre: a hook clamp needs **116.5 mm above** and **87.5 mm below** a band or a rail. Below a wall clamp the hook's 50 mm lift sets the limit; above it, the 80 mm of straight access kept below the lock. Checked on dowels 1, 3 and 5, and a wall clamp (or the whole middle rail) moved 5 mm nearer must block a hook at the edge (it does).
- **One rod:** the CAD limit is **125 mm** between hook centres (the upper hook's 80 mm straight lock access then touches the lower hook). **Use at least 135 mm:** 2 × 2.5 mm for placing each hook by hand from a tape mark, and 5 mm so the driver handle and your fingers clear the lower hook.
- **Same height on neighbouring rods:** allowed, no stagger needed. The rear saddle goes in between the two rods and behind its own.
- **End caps (A):** each cap keeps its 35 mm axial service path with hooks at the height limits on every rod.

## Shopping list

Everything from **amazon.de** except the pine rods (OBI). Prices include VAT, without delivery; "free delivery" is usually only for a qualifying first order. SC-Normteile (the A2 screws and nuts) charge €3.39 standard delivery in Germany (at checkout). Quantities: 5 rods; 7 hooks.

**Common**

| Item | Need | Buy | Price | Listing |
|---|---:|---|---:|---|
| Döllken pine round rod Ø22 × 2400 | 5 | 5 | 5 × €7.99 | [OBI 1040963](https://www.obi.de/p/1040963/doellken-home-rundstab-kiefer-22-mm-laenge-2400-mm) |
| fischer DuoPower 6 × 30 | 15 | 100 | €5.66 | [B019ETZ2ZU](https://www.amazon.de/dp/B019ETZ2ZU) |
| Bosch masonry drill Ø6 (CYL-3, round shank) | 1 | 3 | €4.56 | [B00141B3UA](https://www.amazon.de/dp/B00141B3UA) |
| Kynup digital calipers 150 mm | 1 | 1 | €18.78 | [B0DCFT4B65](https://www.amazon.de/dp/B0DCFT4B65) |

**Option A**

| Item | Need | Buy | Price | Listing |
|---|---:|---|---:|---|
| SPAX pan head 5 × 70 T20 WIROX (0201010500703); sort heads ≤ Ø10.0 | 15 | 100 | €10.25 | [B007259RZ0](https://www.amazon.de/dp/B007259RZ0) |
| tesa Powerbond Indoor 19 mm (art. 55740, 1.1 mm) | 15 × 18 mm | 1.5 m | €7.45 | [B000MQ7ECO](https://www.amazon.de/dp/B000MQ7ECO) |
| Bosch brad-point wood drill Ø6 (93 / 57) | 1 | 1 | €2.79 | [B0009W86HS](https://www.amazon.de/dp/B0009W86HS) |
| FORMAT counterbore DIN 373 11 × 5 (M6 core hole), HSS, Ø8 shank | 1 | 1 | €10.38 | [B003YCAW6I](https://www.amazon.de/dp/B003YCAW6I) |
| IdtTrade collar DIN 705 A 8 (8 × 16 × 8) | 1 | 2 | €6.66 | [B0C1XCW71F](https://www.amazon.de/dp/B0C1XCW71F) |

**Options B and C**

| Item | Need | Buy | Price | Listing |
|---|---:|---|---:|---|
| SPAX pan head 5 × 50 T20 WIROX (0201010500503); reject heads > Ø10.5 or > 3.4 high | 15 | 100 | €10.38 | [B00725B2KS](https://www.amazon.de/gp/product/B00725B2KS) |
| ISO 4762 M4 × 20 A2-50 (SC-Normteile SC912) | 30 | 50 | €5.69 | [B01IMH0XJK](https://www.amazon.de/dp/B01IMH0XJK) |
| M4 nut DIN 934 A2 (SC-Normteile SC934) | 30 | 50 | €7.98 | [B01H8XRTL4](https://www.amazon.de/dp/B01H8XRTL4) |
| Feeler gauge set, long 200 × 12.7 mm blades, 0.05–1.00 incl. 0.50 (MIB 08079031) | 1 | 20 blades | €16.00 | [B0DWXF6W86](https://www.amazon.de/dp/B0DWXF6W86) |
| *or* single 0.5 mm blades, 100 × 10 (QUARKZMAN) | 1 | 10 | €7.81 | [B0C37FVN7Q](https://www.amazon.de/dp/B0C37FVN7Q) |

**Hooks** (7 on hook clamps; the deep hook, the Horn and Soft J hooks and the Ring holder take the same hardware as `hook-j`)

| Item | Need | Buy | Price | Listing |
|---|---:|---|---:|---|
| ISO 4762 M4 × 30 A2-50, partial thread (SC912) | 14 | 50 | €6.15 | [B01IMH1AXS](https://www.amazon.de/dp/B01IMH1AXS) |
| DSM A2 kit DIN 912 M3–M6, 640 pieces (40 M3 nuts, 40 M4 nuts, M3 × 12, 10 M3 × 20, 10 M4 × 20) | 14 M4 nuts, 7 M3 × 12, 7 M3 nuts | 1 | €21.90 | [B099X4HFBS](https://www.amazon.de/dp/B099X4HFBS) |
| Wera 950 SPKL ball-end L-key 2.5 mm, 112 / 19 mm: use the short arm in the lock screw | 1 | 1 | €6.59 | [B01ASVSO5S](https://www.amazon.de/dp/B01ASVSO5S) |

**Package totals:** common €68.95 + hooks €34.64 + option A €37.53 = **€141.12**. With option B or C (€40.05 instead of A), **€143.64**. Delivery, filament and italicised alternatives are excluded.

Option C needs nothing beyond this list but a plumb line (a string and any weight). The DSM kit's 10 M4 × 20 and 40 M4 nuts can also cover one rod of option B or C. The SC-Normteile M4 × 20 title says full thread (one field says partial); at 20 mm a DIN 912 M4 is full thread anyway.

**No longer needed:** the drilling jig's M4 × 12 / M3 × 12 clamp screws and the QUARKZMAN Ø6 drill stop collar (no step needs a stop on the Ø6 drill; mark the 50 mm wall depth on the masonry drill with tape), the 3DZWMAN heat-set insert kit and the NEIF M6 thin nuts (both served retired hook parts; see History), the M4 × 35 and M3 × 35 clamp bolts (now × 30), the M3 × 20 and M3 × 30 clamp bolts and the SC-Normteile M3 nuts (the M3 clamp versions are gone; the M3 × 12 locks and their nuts come from the DSM kit), the steel bushing, epoxy, set screws, micrometer and test weight of earlier jigs.

## Open risks and tests still to do

The maintainer has printed the coupons and first real parts (the Ring holder, a band support, clamps), but nothing has been load-tested. All of these are open:

- **Load.** No accessory, clamp or rod has a load rating. Test before you hang anything heavy.
- **Hook creep:** hang a known load on a printed hook for days and watch the root and the lip for creep or cracks, on `hook-j` and on the deep hook. About 3.9 kg on a deep hook gives the root stress of 5 kg on `hook-j` (equal stress, not a rating).
- **The Horn's lip:** about 29–32 N pulling its slim lip out into the room gives `hook-j`'s 5 kg root stress (`hook-j`'s lip: about 81 N). Pull a printed one out by hand, and with a strap, before hanging bags or straps that pull forward. Horn and Soft J are unprinted.
- **Option A, screw binding:** the rod-to-support hole offset is a design budget (0.67 worst against 0.725). If a screw binds, open the hole to Ø6.5–7.
- **Option A, the pan head:** whether a head centred by eye enters cleanly, whether the loosely piloted 11 × 5 cuts a round recess, and whether tightening pulls a tilted head flat. Try both on an offcut first.
- **Option A, the tape:** how far the screw squashes it (rod gap 9.8–10.6 assumed) and whether the foam relaxes.
- **Option A, the wall:** plug hold in the real wall, and the screw torque before the head crushes the wood.
- **Wood splitting** near the ends: the end screws sit 16–21 mm from the end grain (12 minimum at the largest float). Unlikely with clearance holes, untested.
- **End-cap retention:** PETG creep may relax the 0.15 mm finger preload, especially on the hanging bottom caps.
- **Options B and C, grip:** the rod hangs on clamp friction alone. Do the pull-down test (load, time, slip) on printed clamps before loading a wall. The band front sees 1.64× the stress the dropped round drum's did; crush-test a printed one.
- **Options B and C, the wall screw:** the 0.5 mm feeler check is the acceptance; the support's printed hole alone allows 2.1–6.2° of tilt.
- **Option C, the joint:** −0.05 mm was chosen on the short coupon pairs; whether the full pieces push together and hang the same way is still to see. Hold the far end of a hanging piece while marking.
- **Option C, untested:** a wall high spot under a web isn't covered by any rule (try it, and report it if it happens).
- **Ring holder:** a test print. Its snap, its hold, the clamp turning on the rod under the pump (see [Ring holder](#ring-holder-test-print)) and the pump's real weight are untested.
- **Thin hook fronts:** 4.85 mm behind the slot. Tighten snug only (~0.2 N·m is near the limit) and see whether they crack.
- **Press fit on the full tongue:** the −0.05 mm fit was picked on a short coupon. Check that the full 35 mm tongue still seats and comes off by hand; otherwise switch to the ribbed fit.
- **Printed retainers:** whether the new nut pockets hold their M4 nuts square, on the bolt axis and at their depth (pick the grip on `nut-pocket-coupon`), whether the M3 retaining lip holds the lock nut, and whether PLA-CF shaves or cracks them.
- **Bridges:** the stepped nut-pocket roofs (band support, rail, rear saddle), the hook's 6.58 mm nut-slot roof and the front's stepped lock recess (on the coupon).
- **Placement:** the integration checks are nominal CAD. Printer tolerances, bowed rods and placement error are not modelled: keep the margins above.

## Rebuild and checks

From this folder, in order:

```sh
FC=/Applications/FreeCAD.app/Contents/Resources/bin/python
$FC scripts/build.py                # option A frame: native model, STEP, STL, cad/model.json
$FC scripts/check.py                # frame checks: cad/checks.json
$FC scripts/accessories.py          # hooks: cad/accessories/, print/accessories/
$FC scripts/accessories_check.py    # cad/accessories/checks.json
$FC scripts/wall_clamp.py           # option B (and C's fronts), the nut-pocket coupon: cad/wall-clamp/, print/wall-clamp/
$FC scripts/wall_clamp_check.py     # cad/wall-clamp/checks.json
$FC scripts/rail_clamp.py           # option C: cad/rail-clamp/, print/rail-clamp/ (after wall_clamp.py: it reads the band support)
$FC scripts/rail_clamp_check.py     # cad/rail-clamp/checks.json
$FC -B scripts/ring_holder.py       # Ring holder: cad/accessories/ring-holder*, print/accessories/ring-holder.stl (--coupon: the ring coupon)
$FC -B scripts/ring_holder_check.py # cad/accessories/ring-holder-checks.json
$FC -B scripts/hook_shapes.py       # Horn and Soft J: cad/accessories/hook-*.step, hook-shapes.json, print/accessories/ (--render: hook-shapes.png)
$FC -B scripts/hook_shapes_check.py # cad/accessories/hook-shapes-checks.json
$FC scripts/integrate.py            # layout, hook windows (A, B, C), cross-package checks: cad/integration/
$FC scripts/render.py               # option A drawings (headless Blender)
$FC scripts/accessories_render.py   # drawings/accessories/
$FC scripts/integrate_render.py     # the hero, options board and in-use drawings
$FC scripts/wall_clamp_render.py    # drawings/wall-clamp/ (option B)
$FC scripts/rail_clamp.py --render  # drawings/rail-clamp/rail-wall.png (--render-compare: rail-section-compare.png)
```

Each check script exits 1 if anything fails and prints the time of every check. Its committed record (`checks.json`, `gates` in the rail and ring-holder checks) holds what it found, never how long it took: the whole report of each run, timings included, goes to the ignored `out/records/` at the same path, and the committed record is rewritten only by a default run that passed and found something different (`scripts/records.py`; an opt-in run, full or fresh, writes only to `out/records/`), so a run leaves `git status` clean. In the default run no check takes over 30 s and no check script over 2 minutes. Some have an opt-in mode (`--full`: the exhaustive reference sweeps, failing if any disagrees; `--fresh`: no saved result reused). `sh check-full.sh` runs every opt-in path of the repository for real, one at a time, and its list is the list. The later scripts refuse stale inputs. No script opens a window.

The generator's and the website's checks are in [generator/README.md](generator/README.md) (`check.sh` and the
others, `site-check.sh`) and `web/check.sh`; `sh check-public.sh` guards what this repository publishes, before every
push ([AGENTS.md](AGENTS.md)).

## Licence

The code (the generator, the scripts, the checks and the website's code) is under the MIT licence: `LICENSE`. The
parts and drawings (`cad/`, `print/`, `drawings/`, the website's pictures and texts, and the files the generator
makes) are under CC BY 4.0: `LICENSE-CC-BY-4.0.txt`. What the project uses from others keeps its own licence:
`THIRD_PARTY_NOTICES.md`, and on the website https://dowels.prepor.dev/licences/.

## History

Decisions, newest last:

- **2026-10-25.** v2 spec frozen: hidden supports, Ø27 click-on caps, a round clamp with a full-face tile and Peg or Scoop heads, stone and graphite.
- **2026-10-25/26.** v3, the maintainer's one-screw mount: one SPAX through the rod and the support into the plug. OBI pine rods (no Ø22 hardwood rod of 1.5 m was found).
- **2026-10-26/27.** Several clamp-on drilling jigs (steel bushing, then a printed reamed guide, an M3 variant). The supports got a flat back, with the tape flat in the joint.
- **2026-10-28.** The drilling jig is dropped: each support's printed Ø5.9 hole is its rod's drill template. The end cap prints closed end down.
- **2026-10-28.** Hooks v5: an integral J hook with a friction cover replaces the tile, the Peg, the Scoop, the M6 anti-rotation nut, the heat-set inserts and the old Ø46 tile clamp. The clamp front prints upright.
- **2026-10-28.** Wall clamps, no hole in the rod: a round Ø46 drum, then the flatter 46 × 28 band. The bottom support with a seat is dropped (three identical clamps, grip only).
- **2026-10-28.** Hook fronts 5 mm thinner (4.85 mm behind the slot), bolts × 30, snug only. Dovetail press fit −0.05 and cover plugs 0.25 from the maintainer's coupons. Rectangular 46 × 46 R8 hook family.
- **2026-10-28.** The jig parts removed from the build; hook room next to the wall clamps computed in `integrate.py`; drawings, README, ACCESSORIES and site rewritten for the current design.
- **2026-10-28.** Deep J hooks: 45 mm reach on unchanged mounts.
- **2026-10-28.** Rail clamp: the band supports joined by a thin 14 × 6 web (the maintainer's pick over the flush band), with no spacer behind the supports. The round knob joint printed loose on every fit, so it became a flat-flanked dovetail; on its coupon the maintainer chose the −0.05 mm pair, the design fit.
- **2026-10-28.** Ring holder for a floor pump, as a test print.
- **2026-10-28.** Two new J-hook shapes on `hook-j`'s exact interface, the maintainer's picks C and D from a set of concepts: Horn (35, 45 mm) and Soft J (35, 45, 55 mm).
- **2026-10-29.** Ring holder v2: a ring that hugs the barrel (bore smaller than the barrel), after the first print was way too loose; the ring coupon came out too loose at every fit, so the holder is built at RING_FIT −0.40.
- **2026-10-29.** The **round wall clamp (old option B) is dropped**: the band clamp is now option B and the rail option C. The M3 clamp versions and every rectangular part (clamp, cover, `hook-j-rect`, the `-rect` deep and new-shape hooks) are dropped too: one M4 hook clamp. The first band support's nut pocket printed loose, so every captive M4 nut now sits in one tighter shared pocket (0.5 mm crush ribs, ramps, a roof stop), with a nut-pocket coupon to pick the grip.
- **2026-10-30.** The Ring holder's ring moved 30 mm farther out (the maintainer's request); the rectangular Ring holder is dropped.
- **2026-11-28.** The Ring holder takes items from Ø23 to 40 mm (was 35 to 40): below Ø35 the ring's section scales with the item by one rule, checked by every existing screen at Ø23 to 30; not print-tested below Ø35.
- **2026-10-31.** The screw base is dropped; accessories use the hook clamp.
