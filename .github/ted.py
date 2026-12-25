"""ted.py lo|none: the v0.45 deck with the extension damage at the high-dose value fitted on UCB CMOS161, or no implant damage at all"""
import sys; from pathlib import Path
v=sys.argv[1]; p=Path('decks/rit_advcmos100/process.in'); s=p.read_text()
def one(a,b):
    global s; assert s.count(a)==1,(s.count(a),a); s=s.replace(a,b)
E='dualpearson angle=7 rotation=30 mult.rot=4 plus.n='
for sp,o,lo in (('arsenic dose=5e+15 energy=20','1','0.065'),('bf2 dose=9e+14 energy=20','1','0.05'),('phosphorus dose=1e+15 energy=25','0.065','0.065'),('bf2 dose=5e+15 energy=28','0.05','0.05')):
    one(f'implant {sp} {E}{o}\n',f'implant {sp} {E}{lo if v=="lo" else 0}\n')
p.write_text(s)
