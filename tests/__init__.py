import os

# Tests never launch a browser: printing a PDF takes seconds, and the suite
# must stay under one. The printing itself is covered by `jsa doctor`.
os.environ["JSA_BROWSER"] = "none"

# Nor do they fetch the shared catalogue's hundreds of real boards. Tests that
# need a catalogue pass one explicitly.
os.environ["JSA_CATALOGUE"] = os.devnull

# Nor do they read employers' application forms over the network.
os.environ["JSA_FORMS"] = "off"

# Nor do they look for where a failing board moved.
os.environ["JSA_REPAIR"] = "off"

# Their databases are thrown away at the end of each test: waiting for the disk
# to confirm every write, as a real workspace should, cost a third of the run.
from jsa.store import Store  # noqa: E402

Store.SYNCHRONOUS = "OFF"
