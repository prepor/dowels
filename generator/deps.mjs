// Resolve bare imports (replicad, replicad-opencascadejs, ...) from the dependency cache outside the project folder:
// node_modules stays out of the source tree. Use: node --import ./deps.mjs <script>.
// The cache defaults to ~/.cache/dowel-replicad (setup.sh installs it); DOWEL_REPLICAD_DEPS overrides it.
import { registerHooks } from 'node:module';
import { homedir } from 'node:os';
import { pathToFileURL } from 'node:url';

export const DEPS = process.env.DOWEL_REPLICAD_DEPS ?? `${homedir()}/.cache/dowel-replicad`;
const parentURL = pathToFileURL(`${DEPS}/package.json`).href;
const bare = (s) => !s.startsWith('.') && !s.startsWith('/') && !/^[a-z][a-z0-9+.-]*:/i.test(s);

registerHooks({
  resolve(specifier, context, nextResolve) {
    if (!bare(specifier)) return nextResolve(specifier, context);
    try {
      return nextResolve(specifier, context);
    } catch {
      return nextResolve(specifier, { ...context, parentURL });
    }
  },
});
