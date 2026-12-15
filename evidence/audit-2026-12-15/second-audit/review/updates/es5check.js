// Parse a polkit rules file with acorn and esprima, ECMAScript 5 only; then run it with a fake polkit.
const fs = require("fs");
const acorn = require("<node-tools>/node_modules/acorn");
const file = process.argv[2];
const src = fs.readFileSync(file, "utf8");
acorn.parse(src, { ecmaVersion: 5, sourceType: "script" });
console.log("acorn ecmaVersion 5: parses");
let esprimaOk = "n/a";
try { const esprima = require("<node-tools>/node_modules/esprima"); esprima.parseScript(src); esprimaOk = "parses"; } catch (e) { esprimaOk = "error " + e.message; }
console.log("esprima:", esprimaOk);
// Run in strict ES5-ish sandbox with a fake polkit
const vm = require("vm");
const rules = [];
const polkit = { Result: { NO: "no", YES: "yes", AUTH_SELF: "auth_self", AUTH_SELF_KEEP: "auth_self_keep", AUTH_ADMIN: "auth_admin", AUTH_ADMIN_KEEP: "auth_admin_keep", NOT_HANDLED: null },
  addRule: function (f) { rules.push(f); }, addAdminRule: function () {}, log: function () {} };
vm.runInNewContext(src, { polkit });
const P = "org.projectatomic.rpmostree1.";
const acts = ["rollback","cleanup","cancel","install-uninstall-packages","install-local-packages","override","deploy","rebase","bootconfig","finalize-deployment","repo-modify","upgrade","repo-refresh","reload-daemon","client-management"];
const subjects = { activeLocal: {local: true, active: true, user: "u", isInGroup: () => true},
  remote: {local: false, active: true, user: "u", isInGroup: () => true},
  inactive: {local: true, active: false, user: "u", isInGroup: () => true},
  // polkit's subject.local/active are booleans; a rule must not treat a non-boolean as true
};
for (const a of acts) {
  const out = {};
  for (const [n, s] of Object.entries(subjects)) out[n] = rules.map(r => r({ id: P + a, lookup: () => undefined }, s))[0];
  console.log(a.padEnd(28), JSON.stringify(out));
}
console.log("rules added:", rules.length);
