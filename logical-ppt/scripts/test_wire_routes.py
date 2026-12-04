"""Exercise the actual browser router on perpendicular, tangent and stacked paths."""
from pathlib import Path
import subprocess
import unittest

class WireRoutes(unittest.TestCase):
    def test_corridors_and_obstacles(self):
        router=Path(__file__).resolve().parents[1]/"tree-view"/"wire-router.js"
        checks="""
const fs=require('node:fs'),vm=require('node:vm'),a=require('node:assert/strict');
const R=vm.runInNewContext(fs.readFileSync(process.argv[1],'utf8')+';WireRouter');
const seg=(x,y,X,Y)=>R.segments([{x,y},{x:X,y:Y}]);
const h=seg(0,10,100,10);
for(const other of [seg(50,0,50,20),seg(80,10,130,10),seg(100,10,100,50),seg(20,12,90,12)])a.ok(R.conflicts(h,other));
a.ok(!R.conflicts(h,seg(0,24,100,24)));
const boxes=[{l:35,t:0,r:60,b:25}];
a.ok(R.blocked(h,boxes));
const path=R.detour({x:0,y:10},{x:100,y:10},1,boxes);
a.ok(path&&!R.blocked(R.segments(path),boxes));
"""
        subprocess.run(["node","-e",checks,str(router)],check=True)
if __name__=="__main__":unittest.main()
