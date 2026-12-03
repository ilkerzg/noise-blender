import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plainlib as P
import shotkit as sk

sk.build_shot("A1", grains=((-4.5, -.8), (4.5, 10.4), 12000), crack=False)
