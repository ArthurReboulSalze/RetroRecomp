#!/bin/bash
# check_root.sh <an x86-64 program, UPX> (inside the ARM64 root): the ARM64 programs and the cross compiler start, any other x86-64 program does not
cd /tmp; uname -m
echo 'int main(void){return 42;}' > a.c; echo 'int main(){return 43;}' > b.cpp
cc a.c -o a && ./a; echo "C $?"; c++ -flto b.cpp -o b && ./b; echo "C++ $?"
U=$1; "$U" -V; echo "upx through bash: $?"
python3 - "$U" <<'P'
import subprocess, sys
for program in (sys.argv[1], '/host/usr/bin/true', '/host/usr/bin/gcc-14'):
    try: print(program, 'RAN', subprocess.run([program, '--version'], capture_output=True).returncode)
    except OSError as e: print(program, repr(e))
P
