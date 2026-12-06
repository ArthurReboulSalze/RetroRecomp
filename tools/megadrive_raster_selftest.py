"""ROM-free row-fetch regression for the adapted production VDP."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from retrorecomp.platforms import build_executable, cmake_target_args
from retrorecomp.core import run,toolchain
from retrorecomp.megadrive_runtime import timing_vdp

# Written here, not in native/md_raster_checks.c: a file under native/ is part of every Mega Drive game's quick-state key (console16_state.state_layout_files).
TABLES = '''/* The table bits each width ignores: the same picture whatever they hold, and a bit in use moves the table (the control). */
static void tables(int h40) {
 const unsigned window_unused=h40?0x3:0x1,window_used=h40?0x4:0x2,sprite_unused=h40?1:0,sprite_used=h40?2:1;
 for(unsigned ignored=0;ignored<=window_unused;++ignored)for(unsigned used=0;used<2;++used) {
  GVDP v;gvdp_init(&v);
  v.reg[1]=0x40;v.reg[12]=h40?0x81:0;v.reg[2]=0x30;v.reg[4]=7;v.reg[13]=0x3f;v.reg[16]=1;
  v.reg[3]=(uint8_t)(0x20|ignored|(used?window_used:0));v.reg[18]=0x80|25;v.reg[5]=0x68;
  for(unsigned x=0;x<32;++x)v.vram[32+x]=0x55;
  for(unsigned x=0;x<64;++x)v.vram[0x8000+25*(h40?128:64)+x*2+1]=1;
  CHECK(gvdp_render_scanline_latched(&v,199,out,0,0)==(h40?320:256) && out[16]==0);
  CHECK(gvdp_render_scanline_latched(&v,200,out,0,0)>0 && out[16]==(used?0:5));
 }
 for(unsigned ignored=0;ignored<=sprite_unused;++ignored)for(unsigned used=0;used<2;++used) {
  GVDP v;gvdp_init(&v);
  v.reg[1]=0x40;v.reg[12]=h40?0x81:0;v.reg[2]=0x30;v.reg[3]=0x20;v.reg[4]=7;v.reg[13]=0x3f;v.reg[16]=1;
  v.reg[5]=(uint8_t)(0x60|(ignored&sprite_unused)|(used?sprite_used:0));
  for(unsigned x=0;x<32;++x)v.vram[32+x]=0x66;
  v.vram[0xc001]=128+8;v.vram[0xc005]=1;v.vram[0xc007]=128+16;
  CHECK(gvdp_render_scanline_latched(&v,8,out,0,0)>0 && out[16]==(used?0:6));
 }
}
'''


def main():
    work=ROOT/'.build/megadrive-raster-selftest';work.mkdir(parents=True,exist_ok=True)
    engine=ROOT/'.deps/segagenesisrecomp/runner'
    (work/'vdp.c').write_text(timing_vdp((engine/'video/genesis_vdp.c').read_text()),encoding='utf-8')
    checks=(ROOT/'native/md_raster_checks.c').read_text(encoding='utf-8')
    assert checks.count('int main(void) {\n')==1
    (work/'checks.c').write_text(checks.replace('int main(void) {\n',TABLES+'int main(void) {\n tables(0);tables(1);\n'),encoding='utf-8')
    (work/'retro_md_game.h').write_text('/* Authored raster fixture. */\n')
    (work/'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroMdRasterChecks C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
foreach(PAL RANGE 0 1)
 add_executable(checks${{PAL}} checks.c vdp.c)
 target_compile_definitions(checks${{PAL}} PRIVATE RR_MD_PAL=${{PAL}})
 target_include_directories(checks${{PAL}} PRIVATE . "{ROOT.as_posix()}/native" "{engine.as_posix()}" "{engine.as_posix()}/video")
 target_compile_options(checks${{PAL}} PRIVATE "$<$<C_COMPILER_ID:MSVC>:/utf-8>")
endforeach()
''',encoding='utf-8')
    cmake,generator=toolchain()
    run([cmake,'-S',work,'-B',work/'build','-G',generator,*cmake_target_args()],log=work/'build.log')
    run([cmake,'--build',work/'build','--config','Release','--parallel','2'],log=work/'build.log')
    results=[dict(standard=standard,**json.loads(run([build_executable(work / 'build', f'checks{pal}')]).strip())) for pal,standard in enumerate(('ntsc','pal'))]
    result=dict(passed=all(r['passed'] for r in results),table_bases=True,results=results)
    (work/'results.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))
if __name__=='__main__':main()
