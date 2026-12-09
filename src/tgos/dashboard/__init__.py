"""TGOS security dashboard.

  model.py    pure view-model: status JSON + attestation + games.yaml -> rows/groups/game readiness (no GTK)
  sources.py  reads the inputs (root helper snapshot, attestation result, games.yaml, attestation.conf)
  actions.py  privileged actions (refresh, attestation, boot-mode switch): command plans + result interpretation
  helper.py   ROOT side: runs the policy engine (`tgos status --json`) and remote attestation, writes /run/tgos
  app.py      GTK4 + libadwaita front end (runs unprivileged): `python3 -m tgos.dashboard`

The dashboard never measures anything itself and never infers a security state from configuration files.
"""
