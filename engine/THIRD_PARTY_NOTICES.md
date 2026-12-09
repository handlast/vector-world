# Third-party notices

## raylib Camera3D conventions

- Project: raylib
- Source: <https://github.com/raysan5/raylib>
- Revision: `c7cb7fb311df9c78b7bb2c08161469919cfc8cc7`
- License: Zlib
- Referenced files: `src/raymath.h`, `src/rcamera.h`
- Use in this project: the eye/target/up camera convention, Look-at basis and
  perspective projection were adapted to the local Python character-cell
  renderer. No raylib runtime is bundled or linked.

Copyright (c) 2013-2026 Ramon Santamaria (@raysan5)

The upstream Zlib license permits use, modification and redistribution provided
the origin is not misrepresented, modified source is marked as altered and the
license notice is retained. The full downloaded notice and source hashes are in
`tmp/open-source-camera/`.

## NumPy

- Project: NumPy
- Source: <https://github.com/numpy/numpy>
- License: BSD 3-Clause
- Use in this project: array storage and the dependency-free batch fallback for
  character-vector projection and selected-cell output.

No NumPy source is bundled in this repository.

## Numba

- Project: Numba
- Source: <https://github.com/numba/numba>
- License: BSD 2-Clause
- Use in this project: optional cached JIT kernel for the large source-cell batch.
  The NumPy fallback remains available when Numba is not installed.

No Numba source is bundled in this repository.
