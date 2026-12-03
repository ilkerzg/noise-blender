import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import plainlib as P
import shotkit as sk

sk.build_shot("A2", grains=((-4.9, 1.), (3., 15.), 18000), crack=True, scrub={"A2-01": (1296, 1391)})
