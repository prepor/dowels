// What a family of parts provides to the generator, the build, the sweep and the parity harness. Adding a family
// means one module that exports a `Family` and one line in
// src/families/index.ts; the harnesses pick it up from there. See README.md, "Adding a family".
import type { Shape3D } from 'replicad';
import type { Rotation, Tessellation } from './export.ts';
import type { Fits } from './fits.ts';
import type { VolumeRange } from './guards.ts';

export interface PartSpec<P> {
  code: string;                    // the print file's name, as the FreeCAD manifest (band-support, clamp-front, ...)
  label: string;
  build(p: P): Shape3D;
  printRotation: Rotation;         // degrees about x, y, z in turn, as the FreeCAD manifest
  mesh: Tessellation;              // the print STL's tessellation: the FreeCAD part's own (for parity)
  volumeRange(p: P): VolumeRange;  // the guard's sanity range at these parameters
  /** The FreeCAD originals at the default parameters (paths relative to Dowel Wall Storage/): the STEP solid, the
   *  print STL and the manifest whose parts[code] holds the print rotation and translation. A `clip` box ([min, max])
   *  compares only that region of both solids (a shared feature checked inside the part it came from). */
  freecad?: { step: string; stl: string; manifest: string; clip?: [[number, number, number], [number, number, number]] };
  /** prismatic: XOR <= 0.001 mm³; swept: the documented Hausdorff / volume tolerance (the parity contract, README "The rules"). */
  parity: 'prismatic' | 'swept';
  /** Not a printed part of this family: a shared feature the parity harness checks against the FreeCAD part it comes
   *  from (B-rep only; the sweep and the mesh comparison skip it). */
  feature?: true;
  /** Solids in the print file (default 1): a coupon plate of separate specimens (rail-key-coupon 8, nut-pocket-coupon
   *  4). The guards, the B-rep and the mesh parity require exactly this many. */
  solids?: number;
  /** Print pose after the rotation: 'centre' (default) centres x and y on the optimal bounding box, as wall_clamp.py,
   *  accessories.py and rail_clamp.py; 'corner' puts its minimum corner at the origin, as scripts/build.py (frame A). */
  pose?: 'centre' | 'corner';
  /** Closed inner shells of the solid (sealed cavities: the U holder's two hollow pockets). The guards, the B-rep
   *  and the mesh parity require exactly solids + innerShells shells, these wound inward. Default 0. */
  innerShells?: number;
  /** The print STL's distance budget in the mesh parity: 'one' (default) the part's deflection; 'summed' twice it, two
   *  independent tessellations' chord errors added (swept accessories: a Horn's FreeCAD print lies ~0.024 from its own
   *  B-rep at a requested 0.02). The mean and the pose stay at one deflection. */
  printBudget?: 'one' | 'summed';
}

/** One sweep variant: family options passed to params() at every swept rod (rail C: a pitch and the rod counts). */
export interface SweepVariant { label: string; options: Record<string, unknown>; offered: boolean;
  /** Only at these rods (a well-chosen worst case: rail C's largest station at its smallest pitch); default every rod. */
  rods?: number[];
  /** Fits other than the defaults (the ends of the accepted ranges: a printer's calibrated pick). */
  fits?: Partial<Fits> }

/** One line of the hardware list: what to buy and how many (for one part). */
export interface HardwareItem { item: string; qty: number; why?: string }

/** One mating check at one parameter set: passes, or fails the sweep loudly with the reason. */
export interface Mating { name: string; ok: boolean; value: number; limit: string; detail?: string }

export interface Family<P> {
  id: string;
  label: string;
  /** Every number of the family. `options`: the family's own parameters beyond the rod and the fits (rail C: rod count,
   *  pitch, piece length); families without any ignore it. */
  params(rodDiameter: number, fits?: Partial<Fits>, options?: Record<string, unknown>): P;
  rod(p: P): number;
  /** The parts at the default parameters (the registry, the demo, parity). */
  parts: PartSpec<P>[];
  /** The parts at these parameters, when the set depends on more than the rod (rail C: one per distinct piece of the
   *  layouts). Default: `parts`. */
  partsFor?(p: P): PartSpec<P>[];
  /** Sweep shape beyond the rod list: the rods to build (default src/sweep.ts SWEEP_RODS + breakpoints) and the variants
   *  per rod (default one, no options). `mode`: the default gate, --full or --explore. */
  sweep?: { rods?(mode: SweepMode): number[]; variants?(mode: SweepMode): SweepVariant[];
    /** Run once a rod before that rod's jobs (the sweep) or that family's parts (the build), each call in its own
     *  worker: build what they share and leave it in `runCache.dir` (rail C: the band support, which every piece job
     *  would otherwise build). With `stages`, once a stage: the stages of one wave in parallel, the waves in turn
     *  (the U holder: its collar and its cavities, then the body), so no worker builds the whole part. */
    prepare?(rod: number, stage?: string, fits?: Partial<Fits>, options?: Record<string, any>): void;
    /** Shape-only negatives of one rod and options share one build, at most this many a job (default 2): 1 when a
     *  part builds fast but its mating is slow (rail C's pieces), so the negatives' matings run in parallel. */
    negativesPerJob?: number;
    /** Variants whose cases run with the negatives when a sweep is split in halves (src/sweep.ts --half), to balance
     *  the two stages (the hook clamp: its fit-end cases). */
    secondHalf?(variant: SweepVariant): boolean;
    /** The prepare stages in waves (default one unnamed stage); `rods` limits them (default every rod). */
    stages?: { waves: string[][]; rods?(mode: SweepMode): number[];
      /** Which variants' jobs need the stages (default all; the others, the negatives and the self-test run at once). */
      for?(variant: SweepVariant): boolean };
    /** Parts a rod job stores, once built and guarded, for later stages of the same sources (src/lib/shapeCache.ts,
     *  key [family, code, rod, fits]; the band sweep's supports for rail C). Never from a negative. */
    share?: string[] };
  /** The rod diameters the generator offers for this family at the default fits (the sweep must pass all of them; see
   *  README). */
  offered: { min: number; max: number };
  /** The offered rods at other fits, when they depend on them (the hooks and holders: the cover plugs' grip moves the
   *  smallest rod whose cover still clears the hook plate). Default: `offered`. */
  offeredFor?(fits: Fits): { min: number; max: number };
  /** Rods where a rule of this family switches (a bolt length...), at the tight side and across it: the sweep always
   *  builds them. */
  breakpoints(p: P): number[];
  /** The derived choices worth showing next to a variant (bolt length, outer size...). */
  notes(p: P): Record<string, string | number>;
  /** The bought hardware for ONE of part `code` at these parameters (each from the same rule as the part: the bolt
   *  length by rod size...); a part a set shares (a clamp's bolts) lists them on one of its parts. Default none. */
  hardware?(p: P, code: string): HardwareItem[];
  /** The cheap checks that make a variant usable, measured on the built parts (rod seat vs rod, bolt reach, plugs
   *  vs heads, tongue vs slot, ...). */
  mating(p: P, parts: Record<string, Shape3D>): Mating[];
  /** Broken variants the sweep runs every time: each must fail the named mating check, or the sweep fails. A variant
   *  changes the parameters the parts are built from, or the built parts themselves. */
  negatives: { label: string; rod: number; options?: Record<string, unknown>; fits?: Partial<Fits>; params?(p: P): P;
    shapes?(s: Record<string, Shape3D>, p: P): Record<string, Shape3D>; mustFail: string }[];
  /** Datums the parity probes need (FreeCAD's ray origins), at these parameters (JSON: numbers, lists, records). */
  datums(p: P): Record<string, unknown>;
}

export type SweepMode = 'default' | 'full' | 'explore';

/** A sweep run's scratch directory (set in its workers; empty outside a sweep): shapes a family's prepare() built once
 *  a rod, as OCCT BREP text, for that rod's jobs. Deleted with the run. */
export const runCache = { dir: '' };

/** The parts of a family at these parameters. */
export const partsOf = <P>(f: Family<P>, p: P): PartSpec<P>[] => (f.partsFor ? f.partsFor(p) : f.parts);

/** The rods a family offers at these fits. */
export const offeredOf = <P>(f: Family<P>, fits: Fits): { min: number; max: number } => (f.offeredFor ? f.offeredFor(fits) : f.offered);

/** A mating check from a measured value and its limit. */
export function mate(name: string, value: number, ok: boolean, limit: string, detail?: string): Mating {
  return { name, ok, value: Math.round(value * 1e6) / 1e6, limit, ...(detail ? { detail } : {}) };
}
