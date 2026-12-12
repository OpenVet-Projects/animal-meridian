# openfda-vet (TypeScript)

TypeScript client for the openFDA Animal & Veterinary Adverse Events API.
See the top-level [`sdk/README.md`](../README.md) for usage examples.

## Requirements

Node 18+ (uses the built-in global `fetch`). No runtime dependencies.

## Build / type-check

```bash
npm install       # installs the only dev dependency, TypeScript
npm run typecheck # tsc --noEmit, strict mode
npm run build     # emits dist/openfda-vet.js + .d.ts
```

## Tests

Run these checks from the source checkout after installing the development dependency.

```sh
npm test
npm run test:package
```

The first command builds the SDK and exercises its public methods with a stubbed fetch implementation. The tests cover query encoding, dates, species labels, incomplete pages, error handling and count responses. Species and report dates use their native fields. Most other counts use the `.exact` suffix by default.

The second command packs the SDK, installs the tarball offline in a temporary project, then type-checks and runs an import. Neither command contacts the FDA.
