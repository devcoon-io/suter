/**
 * generate-artifacts-index.js
 *
 * Scans the artifacts/ folder and writes artifacts-index.json.
 * Cross-references against test_case_ids.json so the dashboard can
 * surface "not tested" cases (expected tests with no artifact folder).
 *
 * Run after updating test artifacts:
 *   node docs/generate-artifacts-index.js
 */

const fs   = require('fs');
const path = require('path');

const artifactsDir    = path.join(__dirname, 'artifacts');
const outputFile      = path.join(__dirname, 'artifacts-index.json');
const testCaseIdsFile = path.join(__dirname, '..', 'test_case_ids.json');

function getArtifactFolders() {
  try {
    return fs.readdirSync(artifactsDir).filter(item => {
      const fullPath = path.join(artifactsDir, item);
      return fs.statSync(fullPath).isDirectory() && !item.startsWith('.');
    });
  } catch (err) {
    console.error('Error reading artifacts directory:', err);
    return [];
  }
}

function findJsonInFolder(folderPath) {
  try {
    const files = fs.readdirSync(folderPath);
    return files.find(f => f.endsWith('.json')) || null;
  } catch {
    return null;
  }
}

function findVideoInFolder(folderPath) {
  try {
    const videosPath = path.join(folderPath, 'videos');
    if (fs.existsSync(videosPath)) {
      const files = fs.readdirSync(videosPath);
      return files.find(f => f.endsWith('.mp4') || f.endsWith('.webm')) || null;
    }
    return null;
  } catch {
    return null;
  }
}

function readArtifactMeta(folderPath, jsonFile) {
  if (!jsonFile) return { group: null, caseId: null };
  try {
    const raw = fs.readFileSync(path.join(folderPath, jsonFile), 'utf8');
    const data = JSON.parse(raw);
    return {
      group: data.test_group || null,
      caseId: data.test_case_id || data.test_case_number || null,
    };
  } catch {
    return { group: null, caseId: null };
  }
}

function flattenExpectedTests(mapping) {
  // Walk test_case_ids.json into a flat list:
  // { folder_module, filename, test_slug, test_case_id, source_path }
  const out = [];
  const ids = (mapping && mapping.test_ids) || {};

  Object.keys(ids).forEach(folder => {
    const folderData = ids[folder];

    if (folderData.tests) {
      Object.keys(folderData.tests).forEach(filename => {
        out.push({
          folder_module: folder,
          filename,
          test_slug:     filename.replace(/\.py$/, ''),
          test_case_id:  folderData.tests[filename],
          source_path:   `tests/${folder}/${filename}`,
        });
      });
    }

    if (folderData.subfolders) {
      Object.keys(folderData.subfolders).forEach(sub => {
        const subData = folderData.subfolders[sub];
        if (!subData.tests) return;
        Object.keys(subData.tests).forEach(filename => {
          out.push({
            folder_module: folder,
            subfolder:     sub,
            filename,
            test_slug:     filename.replace(/\.py$/, ''),
            test_case_id:  subData.tests[filename],
            source_path:   `tests/${folder}/${sub}/${filename}`,
          });
        });
      });
    }
  });

  return out;
}

function humanizeModule(name) {
  const lowercaseJoiners = new Set(['and', 'or', 'of', 'the', 'in', 'for', 'to', 'a', 'an', 'on', 'at', 'with']);
  return name
    .split('_')
    .map((w, i) => {
      if (i > 0 && lowercaseJoiners.has(w.toLowerCase())) return w.toLowerCase();
      return w.charAt(0).toUpperCase() + w.slice(1).toLowerCase();
    })
    .join(' ');
}

const folders = getArtifactFolders();

// Build folder → group label and collect artifact case IDs
const folderGroupMap = {};
const artifactCaseIds = new Set();
const folderEntries = folders.map(folder => {
  const folderPath = path.join(artifactsDir, folder);
  const jsonFile   = findJsonInFolder(folderPath);
  const meta       = readArtifactMeta(folderPath, jsonFile);
  if (meta.group) folderGroupMap[folder] = meta.group;
  if (meta.caseId) artifactCaseIds.add(String(meta.caseId));
  return {
    name:       folder,
    json_file:  jsonFile,
    video_file: findVideoInFolder(folderPath),
  };
});

// Pick a representative group label per (module, subfolder) by majority of its known artifacts
const moduleSubGroupMap = {};
let expected = [];
let testCaseIds = null;
const subKey = (mod, sub) => `${mod}::${sub || ''}`;
const repoRoot = path.join(__dirname, '..');
try {
  testCaseIds = JSON.parse(fs.readFileSync(testCaseIdsFile, 'utf8'));
  expected = flattenExpectedTests(testCaseIds)
    .filter(e => fs.existsSync(path.join(repoRoot, e.source_path)));

  const tally = {};
  expected.forEach(e => {
    const grp = folderGroupMap[e.test_slug] || folderGroupMap[e.test_slug.replace(/^test_/, '')];
    if (!grp) return;
    const key = subKey(e.folder_module, e.subfolder);
    tally[key] = tally[key] || {};
    tally[key][grp] = (tally[key][grp] || 0) + 1;
  });
  Object.keys(tally).forEach(key => {
    moduleSubGroupMap[key] = Object.keys(tally[key]).sort(
      (a, b) => tally[key][b] - tally[key][a]
    )[0];
  });
} catch (err) {
  console.warn('Warning: could not read test_case_ids.json —', err.message);
}

const artifactSlugs = new Set(folders);
const notTested = expected
  .filter(e =>
    !artifactSlugs.has(e.test_slug) &&
    !artifactSlugs.has(e.test_slug.replace(/^test_/, '')) &&
    !(e.test_case_id && artifactCaseIds.has(String(e.test_case_id)))
  )
  .map(e => {
    const key = subKey(e.folder_module, e.subfolder);
    const fallback = e.subfolder
      ? humanizeModule(e.folder_module) + ' - ' + humanizeModule(e.subfolder)
      : humanizeModule(e.folder_module);
    return {
      test_slug:    e.test_slug,
      test_case_id: e.test_case_id,
      test_name:    humanizeModule(e.test_slug.replace(/^test_/, '')),
      test_group:   moduleSubGroupMap[key] || fallback,
      source_path:  e.source_path,
    };
  });

const index = {
  generated_at: new Date().toISOString(),
  folders:      folderEntries,
  expected_total: expected.length,
  not_tested:   notTested,
};

fs.writeFileSync(outputFile, JSON.stringify(index, null, 2));
console.log(
  `Generated ${outputFile} with ${folders.length} artifact folders, ` +
  `${expected.length} expected tests, ${notTested.length} not tested`
);
