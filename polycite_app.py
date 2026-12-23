import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tools.prepare_source import prepare
prepare()
from polycite.app import main
main()
