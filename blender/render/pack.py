import argparse
import json

import farmlib as fl

ap = argparse.ArgumentParser()
ap.add_argument("shot")
ap.add_argument("--check", action="store_true", help="verify only, no upload")
a = ap.parse_args()
b = fl.pack(a.shot, upload=not a.check)
print(json.dumps(b, indent=1))
