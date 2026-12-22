# In the lab container, from /work/tgos: copy the test scripts of this checkout into the VM "rehearsal".
# Written on 2026-12-11 for the rehearsals of physical_restarts.py; lab/suite/provoke_restarts.py calls it.
cd /work/tgos && tar --exclude=__pycache__ -cf - lab/suite tests/system tests/vectors/fc45-uki | lab/vm-ssh.sh rehearsal 'sudo rm -rf repo; mkdir repo; tar -xf - -C repo; ls repo'
