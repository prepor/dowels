# Sources and provenance

This is original custom CAD, built only by the scripts in `scripts/`. No downloaded product geometry, remix file or external model is embedded. The third-party assets are the render texture (below) and the website's two fonts, [Geist Mono](https://github.com/vercel/geist-font) and [Instrument Serif](https://github.com/Instrument/instrument-serif) (SIL Open Font License 1.1, their licence texts beside them in `web/assets/fonts/`); the libraries the generator page bundles are in [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md).

| Source | Used for | Scope |
|---|---|---|
| [USSA Simple Joint product](https://www.ussadesign.com/products/copy-of-simple-joint-for-furniture-1) | The original inspiration for demountable attachments on round dowels | Concept only; no dimensions or geometry copied |
| [Ruland two-piece shaft collars](https://www.ruland.com/technical-resources/technical-video/informational-series/info-two-piece) | The two-piece idea behind the hook clamps and the wall clamps | Metal collars do not validate printed clamps on wood |
| [ambientCG Wood096](https://ambientcg.com/view?id=Wood096), [CC0](https://docs.ambientcg.com/license/) | Pale pine texture on the rods in every render | Licence and file hashes in `drawings/textures/LICENSE.json` |
| [OBI Döllken pine rod 1040963](https://www.obi.de/p/1040963/doellken-home-rundstab-kiefer-22-mm-laenge-2400-mm) | Ø22 × 2400, cut to 1500: the dowel the design is drawn for | Sole sourcing exception: Amazon has no Ø22 pine ≥ 1.55 m. Beech B089PPYJ8G is Ø22 ± 1, so most need sorting; not recommended |
| [SPAX pan head (Halbrundkopf) 5 × 70 B007259RZ0](https://www.amazon.de/dp/B007259RZ0), SPAX 0201010500703; [SPAX catalogue 2026 p. 49](https://www.wz-befestigungssysteme.de/fileadmin/premiumpartner/spax/kataloge/SPAX_Katalog_Profi_01-2026.pdf#page=49), [ETA-12/0114 Annex A22](https://dlp.spax.com/index.php?open=7654c5ca1c01b5d8b38b29e063246ea3) | Option A screw: WIROX, T20, 61 mm thread; head Ø9.9 ± 0.6 (9.3–10.5) × 3.4 max, flat bearing face | Sold as full thread, but the thread stops ~9 mm under the head. Sort heads to ≤ Ø10.0 and check threads ≤ 5.1 (`README.md`) |
| [SPAX pan head 5 × 50 B00725B2KS](https://www.amazon.de/gp/product/B00725B2KS), SPAX 0201010500503 | Options B and C wall screw; head Ø9.9 nominal (catalogue p. 49) | The ETA range for d = 5 pan heads (Ø9.3–10.5 × 3.4 max) is what `wall_clamp_check.py` checks; reject heads outside it |
| [fischer DuoPower 6 × 30 B019ETZ2ZU](https://www.amazon.de/dp/B019ETZ2ZU); screw length ≥ fixture + plug length + screw diameter | Wall plug, flush in a Ø6 hole, accepts Ø4–5 screws | Hold in the actual wall is untested |
| [tesa Powerbond Indoor B000MQ7ECO](https://www.amazon.de/dp/B000MQ7ECO), [manufacturer datasheet, BNR 55740](https://www.tesa.com/en-gb/files/download/11244084%2C4%2Cmedium-11244084.pdf) | Option A: 19 mm × 1.5 m; datasheet gives 1100 µm = 1.1 mm thickness | Check before cutting; a thicker roll moves the rod out beyond the checked 9.8–10.6 mm gap |
| [FORMAT DIN 373 11 × 5 (M6 core hole) B003YCAW6I](https://www.amazon.de/dp/B003YCAW6I) | Option A recess: Ø11 cutter, Ø5 pilot, Ø8 shank, HSS | About 0.5 mm radial pilot play in the Ø6 hole: the checks carry up to 0.625 mm recess offset (Ø6.2 hole, design value). No Ø10.5–12 cutter with a Ø5.5–6 pilot was found on amazon.de |
| [IdtTrade DIN 705 A 8 collar B0C1XCW71F](https://www.amazon.de/dp/B0C1XCW71F) | 8 × 16 × 8 A2 set-screw collar: the counterbore's depth stop on the printed ring | Modelled envelope |
| [Bosch wood drill B0009W86HS](https://www.amazon.de/dp/B0009W86HS), [CYL-3 masonry B00141B3UA](https://www.amazon.de/dp/B00141B3UA) | Ø6 × 57 flute × 93 overall / Ø6 × 60 working × 100 overall, round shanks | The brad-point drills each support and its rod on the bench and reams the printed Ø5.9 hole (h9 assumed, not measured) |
| [Kynup calipers B0DCFT4B65](https://www.amazon.de/dp/B0DCFT4B65) | 150 mm, resolution 0.01 mm, accuracy ±0.02 mm | Screw heads and threads, rods and tape |
| A floor pump | The Ring holder's default item: barrel Ø35.1 mm, measured (design range 35.0–35.2); the thin second tube Ø12–16 and the head estimated from a photo; 2 kg weight estimated, not weighed | Design inputs, not a product source; only the barrel is measured |
| [DSM 640-piece A2 kit B099X4HFBS](https://www.amazon.de/dp/B099X4HFBS) | 40 M3 and 40 M4 nuts (DIN 934), M3 × 12 for the hook locks, 10 M4 × 20 | Nut envelopes M4 7 AF × 3.2 and M3 5.5 AF × 2.4; measure supplied hardware |
| SC-Normteile SC912 ISO 4762 A2-50: [M4 × 30 B01IMH1AXS](https://www.amazon.de/dp/B01IMH1AXS), [M4 × 20 B01IMH0XJK](https://www.amazon.de/dp/B01IMH0XJK) | Hook clamp bolts (× 30) and wall-clamp and rail bolts (× 20) | The × 30 has a partial thread (DIN 912 b ≈ 20 mm): checked to reach 16.3 mm past the captive nut (ACCESSORIES.md). Standard values, not measured |
| SC-Normteile SC934 DIN 934 A2 nuts: [M4 B01H8XRTL4](https://www.amazon.de/dp/B01H8XRTL4) | Wall-clamp and rail nuts beyond the kit's 40 | Same envelope as the kit |
| [MIB feeler gauge set 08079031 B0DWXF6W86](https://www.amazon.de/dp/B0DWXF6W86), [QUARKZMAN 0.5 mm blades B0C37FVN7Q](https://www.amazon.de/dp/B0C37FVN7Q) | Options B and C (band and rail) head check: a 0.5 mm blade must not go under the wall screw's head | A narrow or bent blade that reaches the whole rim |
| [Wera 950 SPKL 2.5 mm L-key B01ASVSO5S](https://www.amazon.de/dp/B01ASVSO5S); arm lengths 112 / 19 mm from [Klium's product page](https://www.klium.com/en/wera-950-spkl-socket-spanner-multicolour-metric-25-x-112-mm-05022604001-41830) | The hooks' M3 × 12 lock, from below: short arm in the screw, long arm level under the hook | `integrate.py` checks this use at every published limit; the long arm straight down is a negative variant: its shaft runs into the B/C (band and rail) wall-clamp cover and into the hook below at 125 and 135 mm spacing |

The Amazon pages for the rods' pine, the plugs, the tape, the drills, the calipers, the collar and the DSM kit
were opened on **2026-10-26**; the SPAX 5 × 70, its catalogue and ETA pages and the counterbore on
**2026-10-27**; the SC-Normteile screws and nuts, the SPAX 5 × 50, the feelers and the L-key on **2026-10-28**. See the
README's [shopping list](../README.md#shopping-list).

Option C (the rail clamp), the deep hook, the Horn and Soft J hooks and the Ring holder need no new hardware: the rail
takes option B's screws, plugs, bolts and nuts, the hooks and the Ring holder `hook-j`'s lock.

No longer used: the drilling jig and everything it needed (the mathys DIN 179 bushing, UHU endfest 300, DIN 914 set
screws, the AUTOUTLET micrometer, the DIPSE test weight, the QUARKZMAN Ø6 drill stop B0D1CGBB7W), and with the retired
hook parts the 3DZWMAN insert kit B0FLJLMTCN, the NEIF M6 thin nuts B0GQRGQD66 and the GUEEYUAW M4 × 35 bolts
B0FHB6TQ5G (see the README's History). With the M3 clamp versions (dropped 2026-10-29) went the SC-Normteile M3 × 30
B01IMH179A, M3 × 20 B01IMH0IUE and M3 nuts B01H8XRSXI; the M3 × 12 locks and their nuts still come from the DSM kit.
