# the first press of a session, 1 ms after the pointer has come into being, or (warm) after it has been there for a second
import sys, time
sys.path.insert(0, "/run/kit")
from fake import Fake
f = Fake()
if sys.argv[1] == "warm": f.move(900, 700); time.sleep(1)
f.move(1730, 45); time.sleep(float(sys.argv[2])); f.button(1); time.sleep(.03); f.button(0); time.sleep(.2)
