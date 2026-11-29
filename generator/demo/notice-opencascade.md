## Open CASCADE Technology (the geometry kernel of the generator)

The generator page builds each part it offers in your browser with **Open CASCADE Technology (OCCT)**, a C++ CAD
kernel compiled to WebAssembly. This site makes use of, and is based on, facilities provided by the Open
CASCADE Technology software.

### What ships

Two files on this site come from the npm package
[`replicad-opencascadejs`](https://www.npmjs.com/package/replicad-opencascadejs) version 1.1.0. Their bytes
are exactly as published there.

- `generator/replicad_single.wasm`: the compiled library. 22,980,267 bytes, SHA-256
  `4c9f22e9f3828dca6f3c95405934cdbe624e593c35266f47f392ab337478dbde`.
- Its JavaScript loader, `replicad_single.js` (SHA-256
  `018e57538fcb773f0124eae60aee4de693d3aae01c55b2b883a874911ab121c3`). The bundler copies it into
  `generator/worker.js`, re-formatting it but not otherwise changing it.

### What was checked here, and what was not

- **Checked here:** the two files are byte for byte the npm package's (the SHA-256 above); the package matches its
  entry in this site's lock file; its files are the ones committed in the replicad repository at commit
  `e4b05f67dc4e2393a876ce8c5064a9c93db05bf1`; and the three source archives below have the SHA-256 listed.
- **Reconstructed from upstream's build files, not checked by a rebuild:** the OpenCascade.js revision and its image,
  the OCCT revision and the patches applied to it, and the Emscripten version. They come from replicad's build
  script, OpenCascade.js's dependency list and Dockerfile, and the published image's labels. No one has rebuilt the
  wasm here to compare it byte for byte, the OCCT source inside the build image was not inspected, and which image
  digest the package's publisher pulled is not recorded.

According to those build files, the two files were built from three layers:

| Layer | What it is | Revision |
|---|---|---|
| [Open CASCADE Technology](https://github.com/Open-Cascade-SAS/OCCT) 8.0.1 | the CAD kernel | tag `V8_0_1`, commit `b8f597c677811d1f9f4d8a97f5ae2825c0353a42` |
| [OpenCascade.js](https://github.com/taucad/opencascade.js) (TauCAD) | the bindings generator, build system and patches that compile OCCT to WebAssembly | commit `ebd263f15337b440b391492af073662707e86482`, built as image `ghcr.io/taucad/opencascade.js:canary-ebd263f1-single-threaded` |
| [replicad-opencascadejs](https://github.com/sgenoud/replicad/tree/e4b05f67dc4e2393a876ce8c5064a9c93db05bf1/packages/replicad-opencascadejs) 1.1.0, by Steve Genoud | the list of bound classes, the compiler flags and six small C++ wrappers | replicad tag `v1.1.0`, commit `e4b05f67dc4e2393a876ce8c5064a9c93db05bf1` |

The same files name Emscripten 5.0.1 as the compiler (image `emscripten/emsdk:5.0.1@sha256:c89732ef63a56de5a96395c5a8c1c7904f7420131a045406e6fedc4cbe1cc198`).

### Changes from the original sources

This site makes no changes of its own. It ships the published files as they are.

According to its build files, the upstream build changes two things. OpenCascade.js applies these changes to every
build:

- **OCCT source** (`src/patches/` in OpenCascade.js):
  - `using` declarations in `BlendFunc_ChamfInv.hxx`, `BlendFunc_ConstThroatInv.hxx` and
    `BRepAlgoAPI_Algo.hxx` are replaced by explicit forwarding methods, and two leaked macros are
    `#undef`ed in `IntCurve_IntConicConic.lxx`;
  - the debug-dump macros in `Standard_Dump.hxx` become no-ops when `OCCT_NO_DUMP` is defined, and the
    build defines it;
  - explicit `noexcept` destructors are added to seven classes (`Resource_Manager`, `BOPAlgo_ShapeSolid`,
    `BRepFill_NSections`, `BRepOffsetAPI_ThruSections`, `BRepMeshData_Edge`, `BRepBlend_Line`,
    `STEPCAFControl_ActorWrite`);
  - the run-time type registration of `STEPCAFControl_Controller` is written out by hand.

  The patch scripts themselves are the exact record of these changes.
- **Emscripten's embind runtime** (`libembind.js`, part of the loader) is patched for overload dispatch
  (`src/patches/libembind-overloading.patch`).

### Licences

- **OCCT** is licensed under the GNU Lesser General Public License version 2.1, with the Open CASCADE
  exception. Copyright © OPEN CASCADE SAS. In its own words (`README.md` at `V8_0_1`): "Open CASCADE
  Technology is free software; you can redistribute it and/or modify it under the terms of the GNU Lesser
  General Public License version 2.1 as published by the Free Software Foundation, with a special exception
  defined in the file `OCCT_LGPL_EXCEPTION.txt`."

  The exception, exactly as shipped in `OCCT_LGPL_EXCEPTION.txt` at that revision:

  > Open CASCADE exception (version 1.0) to GNU LGPL version 2.1.
  >
  > The object code (i.e. not a source) form of a "work that uses the Library"
  > can incorporate material from a header file that is part of the Library.
  > As a special exception to the GNU Lesser General Public License version 2.1,
  > you may distribute such object code incorporating material from header files
  > provided with the Open CASCADE Technology libraries (including code of CDL
  > generic classes) under terms of your choice, provided that you give
  > prominent notice in supporting documentation to this code that it makes use
  > of or is based on facilities provided by the Open CASCADE Technology software.

- **OpenCascade.js** is licensed `LGPL-2.1-only WITH Open-CASCADE-Exception-1.0` (its `package.json`). Its
  `LICENSE` is the LGPL 2.1 text and its `LICENSE.OCCT-Exception` repeats the exception above.
- **replicad-opencascadejs** is licensed `LGPL-2.1-only` (its `package.json`), and its `LICENSE` is the
  LGPL 2.1 text.
- The full text of the GNU LGPL 2.1: {{lgpl}}.
- This site's own code has its own licence ({{own}}) and is not covered by the LGPL.
  It uses the library only through the loader's JavaScript interface. The wasm is a separate file, and you
  can replace it together with the loader (see below).
- The WebAssembly file and the loader also contain parts of Emscripten 5.0.1 under their own permissive
  licences:
  - Emscripten's runtime: MIT / University of Illinois NCSA;
  - the mimalloc memory allocator: MIT, Copyright (c) 2018-2021 Microsoft Corporation, Daan Leijen;
  - musl libc: MIT;
  - LLVM libc++, libc++abi and compiler-rt: Apache-2.0 WITH LLVM-exception.

### Where the source is

The source of these two files, at the revisions above, is offered at
**https://github.com/prepor/dowels/releases/tag/third-party-sources**:

| Archive | SHA-256 |
|---|---|
| `occt-V8_0_1-b8f597c677811d1f9f4d8a97f5ae2825c0353a42.tar.gz` (43.0 MiB) | `dba62b81078dd43cec23feba89432be301582341001edad1b93342ad8bda35ea` |
| `opencascade.js-ebd263f15337b440b391492af073662707e86482.tar.gz` (4.2 MiB) | `1e0342c8dbdc04d1835c776d5e95ab25fcad56a5f4cafcbecad92a959b6b00b7` |
| `replicad-v1.1.0-e4b05f67dc4e2393a876ce8c5064a9c93db05bf1.tar.gz` (16.6 MiB) | `92180710da11a6e67ab75eaac8b494b29d32011415c22e29f7fecb1c796da783` |

The same revisions are public in the upstream repositories linked above.

### Rebuild it, or use your own

You can rebuild the library, or change it, and build this site with your build. The loader and the wasm are made as a
pair: replace them together, never one without the other.

1. **Your build.** The container commands here are taken from upstream's instructions (replicad-opencascadejs's
   build script and OpenCascade.js's image build); they were not run here. In the replicad archive's
   `packages/replicad-opencascadejs/build-config`, this writes `replicad_single.js` and `replicad_single.wasm`:
   ```sh
   docker run --rm -v "$(pwd):/src" -u "$(id -u):$(id -g)" \
     ghcr.io/taucad/opencascade.js:canary-ebd263f1-single-threaded link custom_build_single.yml
   ```
   If that image is no longer published, build it first, in the OpenCascade.js archive's folder, under a name of your
   own, then use that name (here `ocjs:canary-ebd263f1-single-threaded`) in place of the `ghcr.io/...` image above:
   ```sh
   docker build --target final-single -t ocjs:canary-ebd263f1-single-threaded \
     --build-arg REVISION=ebd263f15337b440b391492af073662707e86482 \
     --build-arg OCJS_SOURCE_DATE_EPOCH=1785713531 \
     --build-arg VERSION=3.0.0-canary.ebd263f1 .
   ```
   To change OCCT itself, change the OCCT tree that this image build compiles, then build the image and link again.
2. **This site with your build**, from the project root, with `YOUR_BUILD` the folder that holds your two files and
   `WHAT_CHANGED` one sentence on what your build changes. The dependencies go into the dependency folder (any folder
   outside the working tree); your two files replace the package's there; the notice command writes their sizes and
   SHA-256 into this notice and says that the library is changed and how (a changed library must be described as
   changed); then the site builds. The build refuses a loader or a wasm this notice does not name.
   ```sh
   # from the project root
   export DOWEL_REPLICAD_DEPS=~/.cache/dowel-replicad
   mkdir -p "$DOWEL_REPLICAD_DEPS"
   cp generator/package.json generator/package-lock.json "$DOWEL_REPLICAD_DEPS/"
   npm ci --prefix "$DOWEL_REPLICAD_DEPS" --no-audit --no-fund
   cp "$YOUR_BUILD/replicad_single.js" "$YOUR_BUILD/replicad_single.wasm" "$DOWEL_REPLICAD_DEPS/node_modules/replicad-opencascadejs/dist/"
   node --import ./generator/deps.mjs generator/demo/notices.mjs --library-changed "$WHAT_CHANGED"
   npm --prefix generator run build:site
   ```
   The site is in `dist/`. `sh generator/scripts/site-check.sh` follows these steps with a changed wasm on every run.

The release also carries `MANIFEST.md`, the full manifest: what each archive contains, how it was checked,
the exact build flags and the detailed rebuild steps.
