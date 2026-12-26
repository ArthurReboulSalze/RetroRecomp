"""Exercise the real common SDL menus using keys and two virtual controllers.

Test windows are hidden and SDL's video and audio drivers are the dummy ones; no real pad is opened. Everything is written in the
output folder: each run copies the game into a folder of its own, so its datas/ is that folder's. Output is local and opt-in. Does
not measure physical IO.

F2 opens the hub (1.7.4): tiles Controls, Options, Display, ... Quit. Controls opens the four tiles of the two players (keyboard
then gamepad). Enter opens a tile, Esc comes back one level, F2 closes the whole menu. The custom settings per game of
docs/HOST_KIT.md D36 are checked for the Neo Geo: the enhanced mode follows the profile, the MVS/AES key stays in the base file.
"""
import argparse
import configparser
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from retrorecomp import __version__

# Only SDL's virtual devices: a real pad plugged into the computer would join the enumeration.
REAL_PADS_OFF={name:'0' for name in ('SDL_JOYSTICK_HIDAPI','SDL_JOYSTICK_RAWINPUT','SDL_XINPUT_ENABLED',
                                     'SDL_JOYSTICK_WGI','SDL_DIRECTINPUT_ENABLED')}
# SDL scancodes of the default A, B, C, D keys of player 1: S, D, F, E.
DEFAULT_FACE=[22,7,9,8]
KEY_J,KEY_K,LEFTSTICK=13,14,7
HUB,HELP,CONTROLS,OPTIONS=7,1,2,5
PROFILE_ENV='RETRO_RECOMP_SETTINGS'


def environment(script,log,extra=None):
    env={name:value for name,value in os.environ.items() if name.upper()!=PROFILE_ENV}
    env.update({'RETRORECOMP_HOST_TEST_FRAMES':'300','RETRORECOMP_NG_UI_SCRIPT':str(script),'RETRORECOMP_NG_UI_LOG':str(log),
                'SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS':'1','SDL_VIDEODRIVER':'dummy','SDL_AUDIODRIVER':'dummy','SDL_RENDER_VSYNC':'0',
                'SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT':'0x0000/0x0000',**REAL_PADS_OFF})
    env.update(extra or {})
    return env


def records(log):
    return {row['label']:row for row in (json.loads(line) for line in log.read_text(encoding='utf-8').splitlines())}


def launch(exe,output,name,events,folder=None,*args,env=None):
    folder=folder or output/name;folder.mkdir(parents=True,exist_ok=True)
    copy=folder/exe.name
    if not copy.exists():shutil.copyfile(exe,copy)
    script=output/(name+'.events');log=output/(name+'.jsonl')
    script.write_text('\n'.join(events)+'\n',encoding='utf-8')
    result=subprocess.run([str(copy),*map(str,args)],capture_output=True,env=environment(script,log,env),timeout=45)
    if result.returncode:raise RuntimeError(f'{name}: exit {result.returncode}: {result.stderr[-2000:]!r}')
    return records(log),folder


def check(exe,output):
    output.mkdir(parents=True,exist_ok=True)
    # Opening/closing/help/remap inspection/missing F9 must have no sidecars.
    empty,folder=launch(exe,output,'no-files',[
        '0 snap defaults','1 key F1','2 snap help',f'2 capture {output}/help.bmp',
        '3 key F1','4 key F2','5 snap hub','6 key Escape','7 snap closed',
        '8 key F9','9 snap absent','10 quit'])
    assert empty['defaults']['keyboard'][0][:4]==DEFAULT_FACE,empty['defaults']
    assert empty['help']['menu']==HELP and empty['hub']['menu']==HUB and empty['closed']['menu']==0
    assert 'v'+__version__ in empty['help']['version']
    assert empty['absent']['status']=='No compatible quick state to load'
    assert list(folder.iterdir())==[folder/exe.name]
    # The hub: Controls and its four pages, then Options, whose first row runs the filter key; F2 closes from a page.
    # F10 and P are free.
    pages,_=launch(exe,output,'pages',[
        '0 key F2','1 snap hub',f'1 capture {output}/hub.bmp','2 key Return','3 snap controls-hub','4 key Return','5 snap p1-keyboard',
        '6 key Up','7 snap last-row',f'7 capture {output}/controls-combos.bmp','8 key Down','9 snap first-row','10 key Escape',
        '11 snap back-controls','12 key Right','13 key Return','14 snap p1-gamepad','15 key Escape','16 key Escape','17 snap main-hub',
        '18 key Right','19 key Return','20 snap options',f'20 capture {output}/options.bmp','21 key Return','22 snap options-filter',
        '23 key Escape','24 snap back-main','25 key Escape','26 snap game','27 key F2','28 key Return','29 key Return',
        '30 key F2','31 snap f2-closes','32 key F10','33 snap f10-free','34 key P','35 snap p-free','36 quit'])
    assert pages['hub']['menu']==pages['controls-hub']['menu']==HUB
    assert pages['p1-keyboard']['menu']==CONTROLS and pages['p1-keyboard']['player']==0 and pages['p1-keyboard']['gamepad_page']==0
    assert pages['last-row']['row']>0 and pages['first-row']['row']==0   # Up from the first row reaches the last, Down wraps back
    assert pages['back-controls']['menu']==HUB
    assert pages['p1-gamepad']['menu']==CONTROLS and pages['p1-gamepad']['gamepad_page']==1 and pages['p1-gamepad']['player']==0
    assert pages['main-hub']['menu']==HUB
    assert pages['options']['menu']==OPTIONS
    assert pages['options-filter']['menu']==OPTIONS and pages['options-filter']['filter']==2
    assert pages['back-main']['menu']==HUB and pages['game']['menu']==0
    assert pages['f2-closes']['menu']==0
    assert pages['f10-free']['menu']==0 and pages['p-free']['menu']==0
    # F3 order: sharp bilinear, scanlines, xBR, then the flat and curved CRT (no LCD look on a monitor), then none. Two more presses
    # leave scanlines saved.
    names=('first','second','third','fourth','fifth','sixth')
    settings,folder=launch(exe,output,'settings',[
        *[item for n,name in enumerate(names) for item in (f'{2*n} key F3',f'{2*n+1} snap {name}')],
        '12 key F3','13 key F3',
        '14 key F4','15 snap integer','16 key F4','17 snap fitted',
        '18 key F7','19 key F6','20 snap preferences','21 key P','22 snap paused',
        # P1 keyboard: hub, Controls, first tile, first row.
        '23 key F2','24 key Return','25 key Return','26 key Return','27 key J','28 snap p1-remap',
        # Back to the Controls tiles, third tile: player 2's keyboard.
        '29 key Escape','30 key Right','31 key Right','32 key Return','33 key Return','34 key K','35 snap p2-remap',
        '36 key F2','37 quit'])
    assert [settings[name]['filter'] for name in names]==[2,3,1,4,5,0],[settings[name]['filter'] for name in names]
    assert settings['integer']['display_mode']==1 and settings['integer']['fullscreen']
    assert settings['fitted']['display_mode']==2 and settings['fitted']['fullscreen']
    assert settings['preferences']['french']==settings['preferences']['autofire']==1
    assert settings['paused']['menu']==0  # P is free: the machine has no host pause, Enter is the game's own Start
    assert settings['p1-remap']['keyboard'][0][0]==KEY_J,settings['p1-remap']['keyboard']
    assert settings['p2-remap']['keyboard'][1][0]==KEY_K,settings['p2-remap']['keyboard']
    reopened,_=launch(exe,output,'reopened',['0 snap reopened','1 quit'],folder)
    actual=reopened['reopened']
    assert actual['filter']==3 and actual['display_mode']==2 and actual['fullscreen'],actual
    assert actual['french']==actual['autofire']==1 and actual['keyboard']==settings['p2-remap']['keyboard']
    # F4 order (1.7.4): window, pixel-perfect, fit, stretched, window.
    windowed,_=launch(exe,output,'windowed',['0 key F4','1 snap stretched','2 key F4','3 snap windowed','4 quit'],folder)
    assert windowed['stretched']['display_mode']==3 and windowed['stretched']['fullscreen']
    assert windowed['windowed']['display_mode']==0 and not windowed['windowed']['fullscreen']
    restored,_=launch(exe,output,'windowed-reopened',['0 snap restored','1 quit'],folder)
    assert restored['restored']['display_mode']==0 and not restored['restored']['fullscreen']
    pads,folder=launch(exe,output,'controllers',[
        '0 attach 0','0 attach 1','2 snap attached',
        '3 button 0 a 1','3 button 0 b 1','3 button 0 x 1','3 button 0 y 1',
        '3 button 0 start 1','3 button 0 back 1','3 button 1 start 1','3 button 1 back 1',
        '4 snap all-buttons','5 axis 1 leftx 24000','6 snap analog-right',
        '7 button 1 dpleft 1','8 snap opposing','9 axis 1 leftx 0','9 button 1 dpleft 0',
        '9 button 0 a 0','9 button 0 b 0','9 button 0 x 0','9 button 0 y 0',
        '9 button 0 start 0','9 button 0 back 0','9 button 1 start 0','9 button 1 back 0',
        # P1 gamepad page: hub, Controls, second tile; capture of A. Player 2's pad must not be taken.
        '10 key F2','11 key Return','12 key Right','13 key Return','14 key Return','15 button 1 b 1','16 snap wrong-controller',
        '17 button 0 leftstick 1','18 snap assigned',f'18 capture {output}/controls.bmp',
        '19 button 0 leftstick 0','19 button 1 b 0','20 key F2','21 key F6','22 button 0 leftstick 1',
        *[f'{n} snap autofire-{n}' for n in range(23,36)],
        '36 button 0 leftstick 0','37 button 0 leftstick 1','38 snap pad-pause',
        '39 button 0 leftstick 0','40 button 0 leftstick 1','41 snap pad-resume',
        '42 button 0 leftstick 0','43 button 0 rightstick 1','44 snap pad-reset',
        '45 button 0 rightstick 0','46 detach 0','47 detach 1','49 snap removed','50 quit'])
    assert pads['attached']['controllers']==[True,True]
    assert pads['all-buttons']['pads']==[1008,768],pads['all-buttons']
    assert pads['analog-right']['pads'][1]==776 and pads['opposing']['pads'][1]==768
    assert pads['wrong-controller']['capturing']==1
    assert pads['assigned']['capturing']==0 and pads['assigned']['gamepad'][0][0]==LEFTSTICK,pads['assigned']
    pulses=[bool(pads[f'autofire-{n}']['pads'][0]&16) for n in range(23,36)]
    assert True in pulses and False in pulses
    assert all(a != b for a,b in zip(pulses,pulses[1:])), pulses
    assert pads['pad-pause']['menu']==pads['pad-resume']['menu']==0
    assert pads['pad-reset']['menu']==0 and pads['pad-reset']['frame']>pads['pad-resume']['frame']
    assert pads['removed']['controllers']==[False,False]
    padreopened,_=launch(exe,output,'pads-reopened',['0 snap persisted','1 quit'],folder)
    assert padreopened['persisted']['gamepad'][0][0]==LEFTSTICK
    # F8/F9 reach the real shared event loop and disk path, then a fresh process.
    saved,folder=launch(exe,output,'quickstate',[
        '3 key F8','4 snap saved','14 snap before-load','15 key F9','16 snap loaded','17 quit'])
    assert saved['saved']['status']=='Quick state saved' and saved['loaded']['status']=='Quick state loaded'
    states=list((folder/'datas/states').glob('*.rrstate'));assert len(states)==1
    assert not (folder/'datas/Retro-Recomp.ini').exists()
    quick,_=launch(exe,output,'quickstate-reopened',['0 key F9','1 snap loaded','2 quit'],folder)
    assert quick['loaded']['status']=='Quick state loaded'
    assert quick['loaded']['frame']==saved['saved']['frame']
    assert not list(folder.rglob('*.tmp'))
    # Enhanced mode is a direct F5 switch, remembered without opening a menu.
    enhanced,folder=launch(exe,output,'enhanced',[
        '0 snap default','0 key F5','1 snap standard','1 key F5','2 snap enabled','3 key F1','4 snap enhanced-help',
        f'4 capture {output}/enhanced-help.bmp','5 key F1','6 key F1','7 snap restart',
        '8 key F8','9 snap saved','10 quit'])
    assert enhanced['default']['enhanced_mode']
    assert not enhanced['standard']['enhanced_mode']
    assert enhanced['enabled']['enhanced_mode'] and enhanced['enabled']['menu']==0
    assert enhanced['enabled']['status']=='Enhanced Neo Geo: ON'
    assert enhanced['enhanced-help']['menu']==HELP and enhanced['restart']['enhanced_mode']
    assert enhanced['saved']['status']=='Quick state saved'
    fresh,_=launch(exe,output,'enhanced-reopened',[
        '0 snap remembered','1 key F5','2 snap standard','3 key F9','4 snap restored',
        '5 key F5','6 snap disabled','7 quit'],folder)
    assert fresh['remembered']['enhanced_mode']
    assert not fresh['standard']['enhanced_mode']
    assert fresh['restored']['enhanced_mode'] and fresh['restored']['status']=='Quick state loaded'
    assert not fresh['disabled']['enhanced_mode'] and fresh['disabled']['menu']==0
    disabled,_=launch(exe,output,'enhanced-disabled-reopened',['0 snap disabled','1 quit'],folder)
    assert not disabled['disabled']['enhanced_mode']
    aes_available=bool(empty['defaults'].get('aes_available'))
    # F11's other place: Home held by the program, or the console AES (retrorecomp/neogeo_home.py)
    other='home' if empty['defaults'].get('home_available') else 'aes' if aes_available else None
    mode_restart=check_mode_restart(exe,output,other) if other else None
    custom=check_profiles(exe,output,other)
    result={'source_exe':str(exe),'source_exe_sha256':hashlib.sha256(exe.read_bytes()).hexdigest(),
            'menus_and_shortcuts':True,'two_virtual_controllers':True,'bindings_persisted':True,
            'default_key_labels':empty['defaults']['key_labels'],'filter_order':[2,3,1,4,5,0],
            'fullscreen_and_filters_fresh_process':True,'f8_f9_fresh_process':True,
            'opening_and_missing_f9_create_nothing':True,'state_bytes':states[0].stat().st_size,
            'enhanced_f5_persisted_and_state_restored':True,
            'aes_available':aes_available,'f11_other_mode':other,'f11_restart':mode_restart,'custom_settings':custom,
            'physical_controller_and_audio_validation':False}
    (output/'result.json').write_text(json.dumps(result,indent=2)+'\n');return result


def runtime_keys(path):
    """The [NeoGeo.Runtime] keys of a settings file as the game wrote it; {} for a file or section that is not there."""
    if not path.exists():return {}
    data=path.read_bytes()
    text=data.decode('utf-16' if data[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig',errors='replace')
    parser=configparser.ConfigParser(strict=False,interpolation=None);parser.read_string(text)
    return dict(parser['NeoGeo.Runtime']) if parser.has_section('NeoGeo.Runtime') else {}


def check_profiles(exe,output,other):
    """D36 for the Neo Geo: F5 (enhanced mode) and F11 (MVS and the other mode), without and with a custom settings file."""
    result={'enhanced_without_variable_base':True,'enhanced_with_profile':True,'profile_leaves_base_bytes':True}
    # Without the variable: the base file takes the mode, no profile folder appears.
    plain,folder=launch(exe,output,'plain-settings',['0 snap default','1 key F5','2 snap standard','3 quit'])
    base=folder/'datas/Retro-Recomp.ini'
    assert plain['default']['enhanced_mode'] and not plain['standard']['enhanced_mode']
    assert runtime_keys(base).get('enhanced')=='0',runtime_keys(base)
    assert not (folder/'datas/profiles').exists()
    # With a profile: it is read and written, the base file does not move (its enhanced=1 is not this game's choice).
    folder=output/'profile-settings';profile=folder/'datas/profiles/Custom.ini';profile.parent.mkdir(parents=True,exist_ok=True)
    base=folder/'datas/Retro-Recomp.ini'
    base.write_bytes(b'[NeoGeo.Runtime]\r\nenhanced=1\r\n')
    profile.write_bytes(b'[NeoGeo.Runtime]\r\nenhanced=0\r\n')
    before=base.read_bytes()
    env={PROFILE_ENV:'Custom.ini'}
    first,_=launch(exe,output,'profile-first',['0 snap read','1 key F5','2 snap toggled','3 quit'],folder,env=env)
    assert not first['read']['enhanced_mode'] and first['toggled']['enhanced_mode'],first
    assert runtime_keys(profile).get('enhanced')=='1',runtime_keys(profile)
    assert base.read_bytes()==before,base.read_bytes()
    again,_=launch(exe,output,'profile-again',['0 snap read','1 quit'],folder,env=env)
    assert again['read']['enhanced_mode']
    # The same game without the variable still reads the base file.
    alone,_=launch(exe,output,'profile-unset',['0 snap read','1 quit'],folder)
    assert alone['read']['enhanced_mode'] and base.read_bytes()==before
    if other:
        result['aes_without_variable_base']=check_aes_key(exe,output,other+'-plain',None,other)
        result['aes_with_profile_base']=check_aes_key(exe,output,other+'-profile','Custom.ini',other)
    else:
        result['aes_without_variable_base']=result['aes_with_profile_base']=None
    return result


def check_aes_key(exe,output,name,profile_name,other):
    """F11 from MVS: `aes` goes to the base file (neogeo_main.c reads it before the kit starts), never to the profile; the
    restarted process is in the other mode and, with a profile, still reads the profile's enhanced mode."""
    folder=output/name;folder.mkdir(parents=True,exist_ok=True)
    base=folder/'datas/Retro-Recomp.ini';profile=folder/'datas/profiles/Custom.ini'
    extra={}
    if profile_name:
        profile.parent.mkdir(parents=True,exist_ok=True)
        # A stray key in the profile is ignored: the game starts in MVS although the profile says AES.
        profile.write_bytes(b'[NeoGeo.Runtime]\r\nenhanced=0\r\naes=1\r\n')
        extra={PROFILE_ENV:profile_name}
    second=folder/'aes.events';second_log=folder/'aes.jsonl'
    second.write_text('0 snap aes\n1 quit\n',encoding='utf-8')
    first=folder/'mvs.events';first_log=folder/'mvs.jsonl'
    first.write_text(f'0 snap mvs\n1 restart-script {second}\n1 restart-log {second_log}\n2 key F11\n',encoding='utf-8')
    copy=folder/exe.name;shutil.copyfile(exe,copy)
    subprocess.run([str(copy)],check=True,env=environment(first,first_log,extra),capture_output=True,timeout=45)
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        if second_log.exists() and 'aes' in second_log.read_text(encoding='utf-8'):
            break
        time.sleep(.1)
    a,b=records(first_log),records(second_log)
    assert a['mvs']['machine_mode']=='mvs' and b['aes']['machine_mode']==other,(a,b)
    assert runtime_keys(base).get('aes')=='1',runtime_keys(base)
    if profile_name:
        assert runtime_keys(profile)=={'enhanced':'0','aes':'1'},runtime_keys(profile)  # the game wrote nothing there
        assert not b['aes']['enhanced_mode']
    else:
        assert not profile.exists()
    return True


def check_mode_restart(exe, output, other):
    """Drive the real F11 close/relaunch twice, with isolated user data."""
    folder=output/'mode-restart';folder.mkdir(exist_ok=True)
    copy=folder/exe.name;shutil.copyfile(exe,copy)
    first=folder/'mvs.events';second=folder/'aes.events';last=folder/'return.events'
    first_log=folder/'mvs.jsonl';second_log=folder/'aes.jsonl';last_log=folder/'return.jsonl'
    last.write_text('0 snap returned\n0 key F9\n1 snap restored\n2 quit\n',encoding='utf-8')
    second.write_text(f'0 snap aes\n0 key F9\n1 snap absent\n2 key F8\n3 snap saved\n'
        f'4 restart-script {last}\n4 restart-log {last_log}\n5 key F11\n',encoding='utf-8')
    first.write_text(f'0 snap mvs\n0 key F8\n1 snap saved\n2 restart-script {second}\n'
        f'2 restart-log {second_log}\n3 key F11\n',encoding='utf-8')
    subprocess.run([str(copy),'--mvs'],check=True,env=environment(first,first_log),capture_output=True,timeout=45)
    deadline=time.monotonic()+45
    while time.monotonic()<deadline:
        if last_log.exists() and 'restored' in last_log.read_text(encoding='utf-8'):
            break
        time.sleep(.1)
    a,b,c=records(first_log),records(second_log),records(last_log)
    assert a['mvs']['machine_mode']=='mvs' and b['aes']['machine_mode']==other and c['returned']['machine_mode']=='mvs'
    assert b['aes']['frame']==a['mvs']['frame']==c['returned']['frame']==0
    assert b['absent']['status']!='Quick state loaded'
    assert b['saved']['status']==c['restored']['status'].replace('loaded','saved')=='Quick state saved'
    states=list(folder.glob('datas/states/*.rrstate'));assert len(states)==2
    return {f'mvs_{other}_mvs':True,'reset_each_time':True,'separate_quick_states':True,'last_mode_remembered':True}


def main():
    p=argparse.ArgumentParser();p.add_argument('exe',type=Path);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();print(json.dumps(check(a.exe.resolve(),a.output.resolve())))
if __name__=='__main__':main()
