// Family contract shared by build.ts, sweep.ts, and the browser generator.
// To add a family: export a Family from src/families/<name>/index.ts and register it in src/families/index.ts.
import type { Shape3D } from 'replicad';
import type { Rotation, Tessellation } from './export.ts';
import type { Fits } from './fits.ts';
import type { VolumeRange } from './guards.ts';

export interface PartSpec<P> {
  code: string;                    // Output filename stem (band-support, clamp-front, ...).
  label: string;
  build(p: P): Shape3D;
  printRotation: Rotation;         // Print orientation (deg about x, y, z).
  mesh: Tessellation;              // Print STL tessellation tolerances.
  volumeRange(p: P): VolumeRange;  // Sanity range for guardPart().
  /** Expected solid count (default 1; > 1 for multi-specimen coupon plates). */
  solids?: number;
  /** Closed inner cavity shells wound inward (default 0; U holder has 2). */
  innerShells?: number;
}

/** One sweep variant: family options and optional fit overrides passed to params(). */
export interface SweepVariant {
  label: string;
  options: Record<string, unknown>;
  offered: boolean;
  /** Restrict variant to specific dowel diameters (default: all swept diameters). */
  rods?: number[];
  /** Non-default fit overrides (e.g. calibrated range endpoints). */
  fits?: Partial<Fits>;
}

/** One bought-hardware line item for a single part. */
export interface HardwareItem { item: string; qty: number; why?: string }

/** One mating check result measured on the built solids. */
export interface Mating { name: string; ok: boolean; value: number; limit: string; detail?: string }

export interface Family<P> {
  id: string;
  label: string;
  /** Compute all part dimensions from dowel diameter, printer fits, and family options. */
  params(rodDiameter: number, fits?: Partial<Fits>, options?: Record<string, unknown>): P;
  rod(p: P): number;
  /** Default part list. */
  parts: PartSpec<P>[];
  /** Dynamic part list when parts depend on options (e.g. rail split pieces). Defaults to `parts`. */
  partsFor?(p: P): PartSpec<P>[];
  /** Sweep configuration (rod list, variants, staged prepare steps, negative batching). */
  sweep?: {
    rods?(mode: SweepMode): number[];
    variants?(mode: SweepMode): SweepVariant[];
    /** Pre-build shared or slow sub-shapes into runCache.dir before part jobs run. */
    prepare?(rod: number, stage?: string, fits?: Partial<Fits>, options?: Record<string, any>): void;
    /** Max shape-only negatives batched per worker job (default 2). */
    negativesPerJob?: number;
    /** Variants assigned to --half negatives to balance split sweep stages. */
    secondHalf?(variant: SweepVariant): boolean;
    /** Staged prepare waves executed sequentially, stages within a wave in parallel. */
    stages?: { waves: string[][]; rods?(mode: SweepMode): number[]; for?(variant: SweepVariant): boolean };
    /** Guarded parts cached in shapeCache.ts for reuse across families (e.g. band-support for rail). */
    share?: string[];
  };
  /** Offered dowel diameter range at default fits. */
  offered: { min: number; max: number };
  /** Offered dowel diameter range when it depends on fits. Defaults to `offered`. */
  offeredFor?(fits: Fits): { min: number; max: number };
  /** Dowel diameters where a geometric or hardware rule switches (always swept). */
  breakpoints(p: P): number[];
  /** Summary metadata shown in build/sweep reports. */
  notes(p: P): Record<string, string | number>;
  /** Bought hardware required for one unit of `code`. */
  hardware?(p: P, code: string): HardwareItem[];
  /** Geometric mating checks run on the built solids. */
  mating(p: P, parts: Record<string, Shape3D>): Mating[];
  /** Deliberately broken variants that must fail their named mating check. */
  negatives: {
    label: string;
    rod: number;
    options?: Record<string, unknown>;
    fits?: Partial<Fits>;
    params?(p: P): P;
    shapes?(s: Record<string, Shape3D>, p: P): Record<string, Shape3D>;
    mustFail: string;
  }[];
}

export type SweepMode = 'default' | 'full' | 'explore';

/** Scratch directory for BREP shapes shared between prepare() stages and part jobs. */
export const runCache = { dir: '' };

/** Active parts of a family at parameters `p`. */
export const partsOf = <P>(f: Family<P>, p: P): PartSpec<P>[] => (f.partsFor ? f.partsFor(p) : f.parts);

/** Offered dowel diameter range of a family at fits `fits`. */
export const offeredOf = <P>(f: Family<P>, fits: Fits): { min: number; max: number } => (f.offeredFor ? f.offeredFor(fits) : f.offered);

/** Build a Mating check result with 6-decimal rounding. */
export function mate(name: string, value: number, ok: boolean, limit: string, detail?: string): Mating {
  return { name, ok, value: Math.round(value * 1e6) / 1e6, limit, ...(detail ? { detail } : {}) };
}
