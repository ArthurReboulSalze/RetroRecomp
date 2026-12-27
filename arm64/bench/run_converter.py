"""run_converter.py <converter arguments>: RetroRecomp.py from the current folder; the authored ColecoVision BIOS is accepted beside the real one."""
import hashlib
import os
import runpy
import sys

sys.path.insert(0, os.getcwd())
bios = next((value for value in sys.argv if value.endswith('/authcv-bios.rom')), None)
if bios:
    from retrorecomp import coleco_bios
    with open(bios, 'rb') as file:
        coleco_bios.KNOWN = {hashlib.sha256(file.read()).hexdigest(): 'authored stand-in BIOS'}
sys.argv[0] = 'RetroRecomp.py'
runpy.run_path('RetroRecomp.py', run_name='__main__')
