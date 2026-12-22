// Evaluate polkit .rules files with a fake `polkit` object (no polkitd). Usage:
//   node polkit_harness.js RULES_FILE '<json list of cases>'
// Each case: {"action": id, "details": {...}, "subject": {"local":bool,"active":bool,"user":str,"groups":[...]}}
// Prints a JSON list of results ("yes", "no", "auth_admin", ..., or null when no rule decided).
const fs = require("fs");
const [rulesFile, casesJson] = process.argv.slice(2);
const rules = [];
const polkit = {
  Result: { YES: "yes", NO: "no", AUTH_SELF: "auth_self", AUTH_SELF_KEEP: "auth_self_keep",
            AUTH_ADMIN: "auth_admin", AUTH_ADMIN_KEEP: "auth_admin_keep", NOT_HANDLED: null },
  addRule: (f) => rules.push(f),
  addAdminRule: () => {},
  log: () => {},
  spawn: () => { throw new Error("spawn not allowed in harness"); },
};
new Function("polkit", fs.readFileSync(rulesFile, "utf8"))(polkit);
const out = JSON.parse(casesJson).map((c) => {
  const action = { id: c.action, lookup: (k) => (c.details || {})[k] };
  const s = c.subject || {};
  const subject = { local: !!s.local, active: !!s.active, user: s.user || "u", pid: 1234, session: "1",
                    system_unit: s.system_unit, isInGroup: (g) => (s.groups || []).includes(g), isInNetGroup: () => false };
  for (const r of rules) { const v = r(action, subject); if (v !== undefined && v !== null) return v; }
  return null;
});
process.stdout.write(JSON.stringify(out));
