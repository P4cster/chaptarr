// Capture installed npm build-input identities. The accompanying archive retains
// preferred JS/TS, notices and package metadata, not merely minified UI bundles.
const fs = require('fs');
const path = require('path');
const crypto = require('crypto');
const root = path.resolve(process.argv[2]);
const rows = [];
function visit(directory) {
  for (const item of fs.readdirSync(directory, { withFileTypes: true })) {
    const full = path.join(directory, item.name);
    if (item.isSymbolicLink()) continue;
    if (item.isDirectory()) visit(full);
    else if (item.name === 'package.json') {
      const bytes = fs.readFileSync(full);
      let value;
      try { value = JSON.parse(bytes); } catch { continue; }
      if (value.name && value.version) rows.push({ path: path.relative(root, full),
        name: value.name, version: value.version, license: value.license || value.licenses || null,
        repository: value.repository || null, sha256: crypto.createHash('sha256').update(bytes).digest('hex') });
    }
  }
}
visit(root);
fs.writeFileSync(process.argv[3], JSON.stringify(rows, null, 2) + '\n');
console.log('npm build-input package metadata records:', rows.length);
