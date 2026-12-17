const fs = require("node:fs"),
  assert = require("node:assert/strict");
const root = "cdk.out/";
const stack = JSON.parse(fs.readFileSync(root + "TenantForge.template.json"));
const resources = Object.values(stack.Resources);
const assets = Object.values(
  JSON.parse(fs.readFileSync(root + "TenantForge.assets.json")).dockerImages,
).map((a) => a.source.directory);
assert(assets.length);
for (const a of assets) {
  const files = fs
    .readdirSync(root + a, { recursive: true })
    .map((p) => p.replaceAll("\\", "/"));
  for (const path of [
    "src/App.tsx",
    "migrations/versions/003_operations.py",
    "app/bootstrap.py",
    "app/billing.py",
    "app/main.py",
    "app/worker.py",
  ])
    assert(files.includes(path), path);
  assert(
    !files.some((p) => /^(\.local|\.env|\.venv|node_modules|\.git\/)/.test(p)),
  );
}
const db = resources.find((r) => r.Type === "AWS::RDS::DBInstance").Properties;
assert(
  db.StorageEncrypted &&
    db.PubliclyAccessible === false &&
    db.BackupRetentionPeriod >= 7,
);
assert.equal(resources.filter((r) => r.Type === "AWS::ECS::Service").length, 2);
assert(
  resources.filter((r) => r.Type === "AWS::CloudWatch::Alarm").length >= 3,
);
console.log(resources.length, "resources verified");
