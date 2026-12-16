// Runs inside the guest. Keep hits from candidate suites separate from the whole-suite map.
const fs = require('node:fs');
const path = require('node:path');

module.exports = class CandidateCoverage {
  constructor() {
    const [changed, candidates] = JSON.parse(fs.readFileSync('/work/coverage-plan.json', 'utf8'));
    this.candidates = new Set(candidates);
    this.changed = new Map(Object.entries(changed).map(([file, lines]) => [file, new Set(lines)]));
    this.hits = new Map();
    this.seen = new Set();
  }

  onTestResult(test, result) {
    const suite = path.relative(process.cwd(), test.path);
    if (!this.candidates.has(suite) || !result.coverage) return;
    this.seen.add(suite);
    for (const [absolute, entry] of Object.entries(result.coverage)) {
      const file = path.relative(process.cwd(), absolute);
      const changed = this.changed.get(file);
      if (!changed) continue;
      const hits = this.hits.get(file) || new Set();
      for (const [id, count] of Object.entries(entry.s)) {
        const line = entry.statementMap[id].start.line;
        if (count > 0 && changed.has(line)) hits.add(line);
      }
      this.hits.set(file, hits);
    }
  }

  onRunComplete() {
    const hits = Object.fromEntries([...this.hits].map(([file, lines]) => [file, [...lines]]));
    fs.writeFileSync('/work/jest-candidate.json', JSON.stringify({seen: [...this.seen], hits}));
  }
};
