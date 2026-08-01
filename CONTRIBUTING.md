# Contributing

OpenPlant requires Python 3.12+, Node.js 20+, and `uv` or another PEP 517
installer.

```bash
uv venv .venv
uv pip install --python .venv/bin/python -e '.[test]'
npm install --prefix web
.venv/bin/python -m unittest discover -s tests -v
npm test --prefix web
npm run build --prefix web
```

Keep calculation code independent of FastAPI and React. New property methods
must include provenance, valid ranges, deterministic failure behavior, and
regression cases. New unit operations require material and applicable energy
conservation tests. Changes to numerical thresholds must update
`docs/TOLERANCES.md` and include a regression case demonstrating the need.
