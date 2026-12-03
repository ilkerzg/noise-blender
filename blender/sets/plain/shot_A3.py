import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plainlib as P
import shotkit as sk

sk.build_shot("A3", grains=((-2.3, 10.8), (1.6, 16.), 6000), crack=True, focus=lambda f: P.camera(f, "A3")[1])
