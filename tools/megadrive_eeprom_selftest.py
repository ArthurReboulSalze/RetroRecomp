"""Manufacturer-derived, ROM-free serial EEPROM transactions and edge replay."""
from pathlib import Path
import json
import re
import sys
import shutil
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.platforms import build_executable, cmake_target_args
from retrorecomp.core import run, toolchain
from retrorecomp import megadrive_sram, megadrive_memory, megadrive_cart


# The machine's count of master clocks has 32 bits: a write begun just before it turns over (80 s of play), and the next ones, end 5 ms later. The text under test is
# the one the machine gets (megadrive_cart.CLOCK).
TURNOVER = r'''#include <stdio.h>
#include <stdlib.h>
#include "md_eeprom.h"
#define RR_MD_EEPROM_KIND 2
typedef struct { RrMdEeprom eeprom; } RrMdCartState;
static RrMdCartState cart;
static const RrMdCartState *rr_md_cart_state(void) { return &cart; }
@CLOCK@
static uint8_t memory[512];
static uint32_t count;
static unsigned checks;
#define CHECK(x) do { ++checks; if (!(x)) { fprintf(stderr,"FAIL %d: %s\n",__LINE__,#x); exit(1); } } while(0)
static void wire(unsigned scl,unsigned sda) { count+=101;rr_ee_lines(&cart.eeprom,memory,rr_cart_time(count),scl,sda); }
static void lines(unsigned n) { while(n--) { count+=3420;rr_ee_advance(&cart.eeprom,memory,rr_cart_time(count)); } }
static unsigned send(unsigned value) {
    for(unsigned i=0;i<8;++i) { unsigned bit=value>>(7-i)&1;wire(0,bit);wire(1,bit);wire(0,bit); }
    wire(0,1);wire(1,1);unsigned ack=!rr_ee_out(&cart.eeprom);wire(0,1);return ack;
}
static void put(unsigned address,unsigned value) {
    wire(0,1);wire(1,1);wire(1,0);wire(0,0);CHECK(send(0xa0));CHECK(send(address));CHECK(send(value));
    wire(0,0);wire(1,0);wire(1,1);CHECK(cart.eeprom.busy_left);
}
static void stuck(uint32_t now) {            /* an older game's quick state: the chip has waited since the turnover */
    cart.eeprom.busy_left=cart.eeprom.write_ticks;cart.eeprom.pending_mask=1;cart.eeprom.page_base=0;cart.eeprom.pending[0]=0x44;
    cart.eeprom.last_tick=0xfffffe00u;memory[0]=0xff;count=now;
}
int main(void) {
    unsigned hz=53693175u,write=(hz+199u)/200u;
    for(uint32_t begin=0xfffffff0u;begin>0xfff00000u;begin-=0x8000u) {
        memset(memory,0xff,sizeof memory);memset(&cart,0,sizeof cart);rr_ee_init(&cart.eeprom,2,hz);
        count=begin;cart.eeprom.last_tick=begin;
        for(unsigned address=0;address<24;++address) {
            put(address,address+1);
            CHECK(memory[address]==0xff);lines(write/3420u);CHECK(cart.eeprom.busy_left);
            rr_ee_advance(&cart.eeprom,memory,rr_cart_time(count-7u));CHECK((uint32_t)cart.eeprom.last_tick==count);   /* an earlier time is still ignored */
            lines(1);CHECK(!cart.eeprom.busy_left && memory[address]==address+1);
            CHECK(rr_ee_valid(&cart.eeprom,2,hz));
        }
        CHECK(count<begin && cart.eeprom.completed_writes==24);
    }
    stuck(600000000u);lines(1);CHECK(!cart.eeprom.busy_left && memory[0]==0x44);
    stuck(3000000000u);lines((0xffffffffu-count)/3420u-1);CHECK(cart.eeprom.busy_left);lines(200);CHECK(!cart.eeprom.busy_left && memory[0]==0x44);   /* 24 s later */
    printf("{\"checks\":%u,\"passed\":true}\n",checks);return 0;
}
'''


def main():
    project = ROOT / '.build/megadrive-eeprom-selftest'
    project.mkdir(parents=True, exist_ok=True)
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroMdEepromChecks C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(checks "{ROOT.as_posix()}/native/md_eeprom_checks.c")
target_include_directories(checks PRIVATE "{ROOT.as_posix()}/native")
target_compile_options(checks PRIVATE "$<$<C_COMPILER_ID:MSVC>:/utf-8;/W4>")
add_executable(turnover turnover.c)
target_include_directories(turnover PRIVATE "{ROOT.as_posix()}/native")
''', encoding='utf-8')
    (project / 'turnover.c').write_text(TURNOVER.replace('@CLOCK@', megadrive_cart.CLOCK), encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project/'build', '-G', generator, *cmake_target_args()], log=project/'build.log')
    run([cmake, '--build', project/'build', '--config', 'Release', '--parallel', '4'], log=project/'build.log')
    result = json.loads(run([build_executable(project / 'build', 'checks')]).strip())
    result['turnover'] = json.loads(run([build_executable(project / 'build', 'turnover')]).strip())
    bus_project = project / 'bus'
    bus_project.mkdir(exist_ok=True)
    runtime = bus_project / 'runtime'
    shutil.copytree(ROOT/'.deps/segagenesisrecomp/runner',runtime,dirs_exist_ok=True)
    header=runtime/'video/genesis_bus.h'
    header.write_text(megadrive_sram.bus_header(header.read_text()),encoding='utf-8')
    source=runtime/'video/genesis_bus.c'
    source.write_text(megadrive_cart.bus(megadrive_memory.runtime_source(
        megadrive_sram.bus_source(source.read_text()),'bus')),encoding='utf-8')
    for name in ('md_cart.h','md_cart.inc','md_eeprom.h','md_timing.h','md_battery.h','md_battery.c','cart_save.h','cart_save.c','platform_io.h'):
        shutil.copy2(ROOT/'native'/name,bus_project/name)
    (bus_project/'retro_md_game.h').write_text('#include <stdio.h>\n#define RR_MD_ROM_BYTES 0x200000u\n#define RR_MD_SIX_BUTTONS 0\n',encoding='ascii')
    (bus_project/'retro16_state_config.h').write_text(
        '#define RR16_STATE_NAME "Authored EEPROM"\n#define RR16_STATE_ROM "'+'cd'*32+'"\n',encoding='ascii')
    stubs=(ROOT/'native/md_sram_checks.c').read_text().split('static GenesisBus bus;')[0]
    # The fixture's own serial helper is named like the Winsock `send` that MinGW's headers declare: renamed here.
    (bus_project/'fixture.c').write_text(stubs+'\n'+re.sub(r'\bsend\(','eeprom_send(',(ROOT/'native/md_cart_checks.c').read_text()),encoding='utf-8')
    cmake_text='''cmake_minimum_required(VERSION 3.20)
project(RetroMdEepromBusChecks C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
'''
    for kind in (1,2,3):
        cmake_text+=f'''add_executable(bus{kind} fixture.c runtime/video/genesis_bus.c md_battery.c cart_save.c)
target_include_directories(bus{kind} PRIVATE . runtime)
target_compile_options(bus{kind} PRIVATE "$<$<C_COMPILER_ID:MSVC>:/utf-8>")
target_compile_definitions(bus{kind} PRIVATE RR_MD_EEPROM_KIND={kind} RR_MD_EEPROM_WIRING={kind})
if(MINGW)
  target_link_options(bus{kind} PRIVATE -municode)
endif()
'''
    (bus_project/'CMakeLists.txt').write_text(cmake_text,encoding='utf-8')
    run([cmake,'-S',bus_project,'-B',bus_project/'build','-G',generator,*cmake_target_args()],log=bus_project/'build.log')
    run([cmake,'--build',bus_project/'build','--config','Release','--parallel','3'],log=bus_project/'build.log')
    result['bus']=[]
    with tempfile.TemporaryDirectory(prefix='rr-eeprom-') as temp:
        root=Path(temp)
        for kind in (1,2,3):
            exe=build_executable(bus_project / 'build', f'bus{kind}')
            result['bus'].append(json.loads(run([exe]).strip()))
            clean=root/f'clean{kind}/datas/saves/authored.rrsram'
            run([exe,'clean',clean]);assert not clean.parent.parent.exists()
            path=root/f'written{kind}/datas/saves/authored.rrsram'
            run([exe,'write',path]);payload=path.read_bytes();stamp=path.stat().st_mtime_ns
            run([exe,'read',path]);assert path.read_bytes()==payload and path.stat().st_mtime_ns==stamp
    result['fresh_process_battery_reload']=True
    result['clean_launch_creates_nothing']=True
    (project/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
