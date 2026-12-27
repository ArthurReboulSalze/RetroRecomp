/* Lazy MVS NVRAM/card persistence. Fixed data layout, no CPU/ROM/BIOS bytes.
 * Identity includes exact prepared cartridge, selected BIOS and system/region.
 * Deliberately independent of the quick-state runtime ABI. Original work: MIT. */
#define WIN32_LEAN_AND_MEAN
#include "platform_io.h"
#ifndef _WIN32
#include <unistd.h>
#include <fcntl.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <time.h>
#endif
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "geo.h"
#include "retro16_state_config.h"
#include "neogeo_persistence.h"
#include "save_read.h"
/* Scores and card are the board's: Arcade and Home share one file (retrorecomp/neogeo_home.py). */
#ifndef RR_NG_SAVE_ROM
#define RR_NG_SAVE_ROM RR16_STATE_ROM
#endif
enum { HEADER=128, NVRAM_BYTES=65536, CARD_BYTES=2048, PAYLOAD=NVRAM_BYTES+CARD_BYTES };
static uint8_t baseline[PAYLOAD];
static bool enabled,armed,loaded,saved,blocked,held,aside,has_file,writes_off;
static uint64_t disk_hash;
static uint64_t initial_nvram_hash,initial_card_hash;
static wchar_t save_path[32768];
static const uint8_t magic[8]={'R','R','N','V','S','0','0','1'};
static void put32(uint8_t *p,uint32_t v) {for(unsigned n=0;n<4;++n)p[n]=(uint8_t)(v>>(8*n));}
static uint32_t get32(const uint8_t *p) {uint32_t v=0;for(unsigned n=0;n<4;++n)v|=(uint32_t)p[n]<<(8*n);return v;}
static uint64_t hash(const uint8_t *p,size_t n) {
    uint64_t h=14695981039346656037ull;for(size_t i=0;i<n;++i)h=(h^p[i])*1099511628211ull;return h;
}
static void capture(uint8_t *data) {memcpy(data,ngsys.nvram,NVRAM_BYTES);memcpy(data+NVRAM_BYTES,ngsys.memcard,CARD_BYTES);}
bool rr_ng_persist_path(wchar_t *path,size_t capacity) {
    if(!path || capacity<32768)return false;
    char tail[128];wchar_t wide_tail[128];
    snprintf(tail,sizeof(tail),RR_SLASH "datas" RR_SLASH "saves" RR_SLASH "NeoGeo-%.64s.rrsave",RR_NG_SAVE_ROM);
    return rr_executable_directory(path,capacity) && rr_from_utf8(tail,wide_tail,128) && rr_wide_append(path,capacity,wide_tail)==0;
}
/* 1 valid, 0 missing, -1 malformed, -2 held by another program for all of `tries` (save_read.h). Never mutate machine on failure. */
static int read_saved(uint8_t *data,uint64_t *checksum,unsigned *tries) {
    uint8_t *header;size_t size;
    const RrSaveFound found=rr_save_read(save_path,HEADER+PAYLOAD,tries,&header,&size);
    if(found!=RR_SAVE_READ)return found==RR_SAVE_NONE?0:-2;
    bool valid=size==HEADER+PAYLOAD;
    if(valid)valid=!memcmp(header,magic,8) && get32(header+8)==1 && get32(header+12)==3 &&
        get32(header+16)==PAYLOAD && !get32(header+20) && !memcmp(header+32,RR_NG_SAVE_ROM,64) &&
        get32(header+96)==NVRAM_BYTES && get32(header+100)==CARD_BYTES;
    if(valid)for(unsigned n=104;n<HEADER;++n)if(header[n])valid=false;
    if(valid) {
        memcpy(data,header+HEADER,PAYLOAD);
        *checksum=hash(data,PAYLOAD);
        valid=*checksum==((uint64_t)get32(header+28)<<32|get32(header+24));
    }
    free(header);
    return valid?1:-1;
}
#ifdef _WIN32
typedef HANDLE RRSaveLock;
static RRSaveLock lock_save(void) {
    wchar_t name[128];swprintf(name,128,L"Local\\Retro-Recomp-NeoGeo-%.64hs",RR_NG_SAVE_ROM);
    RRSaveLock mutex=CreateMutexW(NULL,FALSE,name);if(!mutex)return NULL;
    DWORD wait=WaitForSingleObject(mutex,5000);
    if(wait!=WAIT_OBJECT_0 && wait!=WAIT_ABANDONED) {CloseHandle(mutex);return NULL;}
    return mutex;
}
static void unlock_save(RRSaveLock mutex) {ReleaseMutex(mutex);CloseHandle(mutex);}
#else

typedef int RRSaveLock;
static RRSaveLock lock_save(void) {
    const char *folder="/tmp";
#ifdef __ANDROID__
    if(getenv("TMPDIR"))folder=getenv("TMPDIR");      /* the app's own: Android has no /tmp */
#endif
    char name[512];snprintf(name,sizeof(name),"%s/retro-recomp-ng-%lu-%.64s.lock",folder,(unsigned long)getuid(),RR_NG_SAVE_ROM);
    int fd=open(name,O_CREAT|O_RDWR|O_CLOEXEC|O_NOFOLLOW,0600);if(fd<0)return 0;
    struct stat st;if(fstat(fd,&st) || !S_ISREG(st.st_mode) || st.st_uid!=getuid() || st.st_nlink!=1){close(fd);return 0;}
    struct timespec delay={0,10000000};
    for(unsigned retry=0;retry<500;++retry) {
        if(!flock(fd,LOCK_EX|LOCK_NB))return fd+1;
        if(errno!=EAGAIN && errno!=EWOULDBLOCK && errno!=EINTR)break;
        nanosleep(&delay,NULL);
    }
    close(fd);return 0;
}
static void unlock_save(RRSaveLock lock){int fd=lock-1;flock(fd,LOCK_UN);close(fd);}
#endif

bool rr_ng_persist_begin(bool use) {
    enabled=use;armed=loaded=saved=blocked=held=aside=has_file=false;disk_hash=0;capture(baseline);
    initial_nvram_hash=hash(ngsys.nvram,NVRAM_BYTES);initial_card_hash=hash(ngsys.memcard,CARD_BYTES);
    if(!enabled)return true;
    if(!rr_ng_persist_path(save_path,32768)) {blocked=true;return false;}
    RRSaveLock mutex=lock_save();if(!mutex) {blocked=held=true;return false;}   /* another copy of the game keeps it */
    uint8_t *data=malloc(PAYLOAD);uint64_t checksum=0;
    unsigned tries=RR_SAVE_TRIES;int result=data?read_saved(data,&checksum,&tries):-2;
    if(result==1) {
        memcpy(ngsys.nvram,data,NVRAM_BYTES);memcpy(ngsys.memcard,data+NVRAM_BYTES,CARD_BYTES);
        memcpy(baseline,data,PAYLOAD);disk_hash=checksum;loaded=has_file=true;
        initial_nvram_hash=hash(ngsys.nvram,NVRAM_BYTES);initial_card_hash=hash(ngsys.memcard,CARD_BYTES);
    }
    if(result==-1) {                                               /* read whole, and not a save of this game: the game goes on without it and saves again */
        aside=rr_save_set_aside(save_path);
        fprintf(stderr,aside?"The save file could not be used: kept aside, the game starts without it.\n":"The save file could not be used nor set aside: nothing is saved.\n");
    }
    free(data);unlock_save(mutex);blocked=held=result==-2 || (result==-1 && !aside);return !blocked;
}
bool rr_ng_persist_held(void) {return held;}
bool rr_ng_persist_aside(void) {return aside;}
void rr_ng_persist_activity(bool active) {
    if(!enabled || blocked || armed)return;
    if(active) {if(!loaded)capture(baseline);armed=true;}
    else if(!loaded)capture(baseline); /* Ignore first-boot initialization until actual game input. */
}
void rr_ng_persist_after_state(void) {if(enabled && !blocked)armed=true;}
/* `tries`: the write of a match's end, which keeps the file it replaces as `<file>.bak` (save_read.h). NULL: any other. */
static bool write_atomic(const uint8_t *data,unsigned *tries) {
    uint8_t header[HEADER]={0};memcpy(header,magic,8);put32(header+8,1);put32(header+12,3);
    put32(header+16,PAYLOAD);uint64_t checksum=hash(data,PAYLOAD);
    put32(header+24,(uint32_t)checksum);put32(header+28,(uint32_t)(checksum>>32));
    memcpy(header+32,RR_NG_SAVE_ROM,64);put32(header+96,NVRAM_BYTES);put32(header+100,CARD_BYTES);
    wchar_t parent[32768],temporary[32768];rr_wide_copy(parent,32768,save_path);
    for(wchar_t *p=parent+3;*p;++p)if(*p==L'\\' || *p==L'/') {
        wchar_t separator=*p;*p=0;
        if(!rr_mkdir(parent))return false;
        *p=separator;
    }
    swprintf(temporary,32768,L"%ls.%lu.tmp",save_path,rr_process_id());
    FILE *file=rr_fopen(temporary,L"wb");if(!file)return false;
    bool okay=fwrite(header,1,HEADER,file)==HEADER && fwrite(data,1,PAYLOAD,file)==PAYLOAD;
    if(okay)okay=rr_flush_file(file);
    if(fclose(file))okay=false;
    if(okay)okay=tries?rr_save_replace_kept(temporary,save_path,tries):rr_replace(temporary,save_path)!=0;
    if(!okay)rr_remove(temporary);return okay;
}
/* The write of the memory to its file: with the lock of the save, after a check that no other copy changed the file since this one read it
 * (a second running copy must not silently overwrite another session's save). */
static bool flush_save(bool backup) {
    RRSaveLock mutex=lock_save();if(!mutex)return false;
    uint8_t *current=malloc(PAYLOAD),*previous=malloc(PAYLOAD);uint64_t checksum=0;
    unsigned tries=backup?RR_SAVE_TRIES:1;                       /* a match's end waits two seconds for a program that has the file open */
    int result=previous?read_saved(previous,&checksum,&tries):-1;
    bool okay=current && ((has_file && result==1 && checksum==disk_hash) || (!has_file && result==0));
    if(okay) {capture(current);okay=write_atomic(current,backup?&tries:NULL);}
    if(okay) {saved=has_file=true;disk_hash=hash(current,PAYLOAD);memcpy(baseline,current,PAYLOAD);}
    free(current);free(previous);unlock_save(mutex);return okay;
}
void rr_ng_persist_writes(bool allowed) {writes_off=!allowed;}
/* Multiplayer (session ABI 8): the save image of this PC, which the host's travels to every seat for the match. "RNG1", the sizes of
 * the MVS NVRAM and of the memory card (u32 each, little endian), then both: the same bytes the .rrsave file holds, in memory only. */
enum { SESSION_HEADER=12,SESSION_SAVE=SESSION_HEADER+PAYLOAD };
size_t rr_ng_session_save(void *out,size_t capacity) {
    if(!out)return SESSION_SAVE;
    if(capacity<SESSION_SAVE)return 0;
    uint8_t *data=out;memcpy(data,"RNG1",4);put32(data+4,NVRAM_BYTES);put32(data+8,CARD_BYTES);
    capture(data+SESSION_HEADER);return SESSION_SAVE;
}
/* The host's bytes replace this machine's NVRAM and card, before the boot digest and after a restart. A guest never writes them to a file
 * (`rr_ng_persist_writes(false)`); a size or a header that is not this board's is refused and changes nothing. */
bool rr_ng_session_save_put(const void *in,size_t size) {
    const uint8_t *data=in;
    if(!data || size!=SESSION_SAVE || memcmp(data,"RNG1",4) || get32(data+4)!=NVRAM_BYTES || get32(data+8)!=CARD_BYTES)return false;
    memcpy(ngsys.nvram,data+SESSION_HEADER,NVRAM_BYTES);memcpy(ngsys.memcard,data+SESSION_HEADER+NVRAM_BYTES,CARD_BYTES);return true;
}
bool rr_ng_persist_close(void) {
    if(!enabled || writes_off)return true;
    if(blocked)return false;
    if(!armed || (!memcmp(baseline,ngsys.nvram,NVRAM_BYTES) &&
                  !memcmp(baseline+NVRAM_BYTES,ngsys.memcard,CARD_BYTES)))return true;
    return flush_save(false);
}
/* Multiplayer (session ABI 8, the host's save at a clean end): the in-memory NVRAM and card to the host's own file, atomically, the file
 * it replaces kept as `<file>.bak`. The same checks as the write at exit (an unchanged memory writes nothing, another copy's newer file is
 * not overwritten); `writes_off`, which stops every other write during a match, does not stop this one. */
bool rr_ng_session_save_commit(void) {
    if(!enabled)return false;
    if(blocked)return false;
    if(!armed || (!memcmp(baseline,ngsys.nvram,NVRAM_BYTES) &&
                  !memcmp(baseline+NVRAM_BYTES,ngsys.memcard,CARD_BYTES)))return true;
    bool okay=flush_save(true);
    if(okay)fprintf(stderr,"[ng] host save written back: nvram %016llx card %016llx\n",
        (unsigned long long)hash(ngsys.nvram,NVRAM_BYTES),(unsigned long long)hash(ngsys.memcard,CARD_BYTES));
    return okay;
}
void rr_ng_persist_report(FILE *file) {
    fprintf(file,",\"persistent_memory\":{\"enabled\":%s,\"loaded\":%s,\"saved\":%s,\"blocked\":%s,"
        "\"nvram_hash\":\"%016llx\",\"card_hash\":\"%016llx\","
        "\"initial_nvram_hash\":\"%016llx\",\"initial_card_hash\":\"%016llx\",\"file_bytes\":%u}",
        enabled?"true":"false",loaded?"true":"false",saved?"true":"false",blocked?"true":"false",
        hash(ngsys.nvram,NVRAM_BYTES),hash(ngsys.memcard,CARD_BYTES),initial_nvram_hash,initial_card_hash,HEADER+PAYLOAD);
}
