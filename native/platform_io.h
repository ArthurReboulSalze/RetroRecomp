/* Small file/settings boundary shared by Windows and POSIX hosts. */
#ifndef RR_PLATFORM_IO_H
#define RR_PLATFORM_IO_H
#include <stdio.h>
#include <wchar.h>
#include <stddef.h>
#include <string.h>
#include <errno.h>
#ifdef __cplusplus
extern "C" {
#endif
#ifdef _WIN32
#include <windows.h>
#include <io.h>
#define RR_SLASH_W L"\\"
#define RR_SLASH "\\"
static inline int rr_from_utf8(const char *s,wchar_t *out,size_t cap) { return MultiByteToWideChar(CP_UTF8,MB_ERR_INVALID_CHARS,s,-1,out,(int)cap)!=0; }
static inline int rr_to_utf8(const wchar_t *s,char *out,size_t cap) { return WideCharToMultiByte(CP_UTF8,0,s,-1,out,(int)cap,NULL,NULL)!=0; }
static inline int rr_exists(const wchar_t *p) { return GetFileAttributesW(p)!=INVALID_FILE_ATTRIBUTES; }
/* Is there a folder `p` now? A caller makes the folders of a path one after the other, from its start: on a network share (\\server\share\games\...)
 * the first two are no folders to make. Windows refuses to create « \\server » and a share's root, without saying « already there »: a server's name
 * alone, or a drive's behind such a prefix, is taken as there (what follows tells), and a folder that answers is there, whatever refused to make it. */
static inline int rr_mkdir(const wchar_t *p) {
    if(CreateDirectoryW(p,NULL)||GetLastError()==ERROR_ALREADY_EXISTS)return 1;
    if(p[0]==L'\\' && p[1]==L'\\') {
        const wchar_t *server=p+(wcsncmp(p,L"\\\\?\\UNC",7)?2:p[7]?8:7);
        if(!wcschr(server,L'\\') || p[wcslen(p)-1]==L':')return 1;        /* « \\server », « \\? », « \\?\UNC », « \\?\UNC\server », « \\?\C: » */
    }
    const DWORD kind=GetFileAttributesW(p);
    return kind!=INVALID_FILE_ATTRIBUTES && (kind&FILE_ATTRIBUTE_DIRECTORY);
}
static inline FILE *rr_fopen(const wchar_t *p,const wchar_t *m) { return _wfopen(p,m); }
static inline int rr_replace(const wchar_t *a,const wchar_t *b) { return MoveFileExW(a,b,MOVEFILE_REPLACE_EXISTING|MOVEFILE_WRITE_THROUGH)!=0; }
static inline void rr_remove(const wchar_t *p) { _wremove(p); }
static inline int rr_copy_new(const wchar_t *a,const wchar_t *b) { return CopyFileW(a,b,TRUE)!=0; }
/* The code page of this PC's narrow texts. A game's own (GetACP) is UTF-8 since its manifest asks for it (retrorecomp/metadata.py), so the PC's is
 * read where Windows keeps it: 65001 there too when the player chose UTF-8 for the whole PC. 0: unknown. */
static inline unsigned rr_system_code_page(void) {
    wchar_t text[16]; DWORD size=sizeof text;
    return RegGetValueW(HKEY_LOCAL_MACHINE,L"SYSTEM\\CurrentControlSet\\Control\\Nls\\CodePage",L"ACP",RRF_RT_REG_SZ,NULL,text,&size)?0:(unsigned)wcstoul(text,NULL,10);
}
static inline int rr_beyond_ascii(const wchar_t *s) { while(s && *s && *s<128)++s; return s && *s; }
/* The settings file holds this PC's narrow texts (« Écouteurs », a sound output's name), shared with games made before 1.20.0 and with the converter.
 * Windows' wide calls convert them with the process's code page: under UTF-8 they misread what is there, and cut what they write. The narrow calls move
 * bytes as they are; these two take them for a text beyond ASCII only, so that the file stays what it was. A UTF-16 file needs neither.
 * The limit: a value in the PC's page whose bytes are UTF-8 too (« CafÃ© ») is read as UTF-8 (« Café »), as the files really written in UTF-8 are.
 * rr_ini_int, for numbers, knows only names in ASCII. */
static inline int rr_ini_bytes(unsigned page,const wchar_t *s,const wchar_t *k,const wchar_t *p,char *names,size_t cap) {
    return page && page!=CP_UTF8 && GetACP()==CP_UTF8 && WideCharToMultiByte(page,0,s,-1,names,(int)cap,NULL,NULL) &&
        WideCharToMultiByte(page,0,k,-1,names+cap,(int)cap,NULL,NULL) && WideCharToMultiByte(CP_UTF8,0,p,-1,names+2*cap,(int)(4*cap),NULL,NULL);
}
static inline int rr_ini_get(const wchar_t *s,const wchar_t *k,const wchar_t *d,wchar_t *out,unsigned cap,const wchar_t *p) {
    const int n=(int)GetPrivateProfileStringW(s,k,d,out,cap,p);
    char names[6*1024],value[2048];wchar_t text[2048];unsigned page;
    if(!s || !k || !cap || (!wcschr(out,0xFFFD) && !rr_beyond_ascii(s) && !rr_beyond_ascii(k)))return n;     /* U+FFFD: bytes that are not UTF-8 */
    if(!rr_ini_bytes(page=rr_system_code_page(),s,k,p,names,1024) || !GetPrivateProfileStringA(names,names+1024,"",value,sizeof value,names+2048) ||
       !MultiByteToWideChar(page,0,value,-1,text,2048))return n;
    size_t length=wcslen(text);
    if(length>=cap && (text[length=cap-1]&0xFC00)==0xDC00 && length)--length;                 /* cut as Windows does, and on a whole character */
    wmemcpy(out,text,length);out[length]=0;
    return (int)length;
}
static inline int rr_ini_set(const wchar_t *s,const wchar_t *k,const wchar_t *v,const wchar_t *p) {
    char names[6*1024],value[2048];unsigned page;
    if(s && k && (rr_beyond_ascii(v) || rr_beyond_ascii(s) || rr_beyond_ascii(k)) && rr_ini_bytes(page=rr_system_code_page(),s,k,p,names,1024) &&
       (!v || WideCharToMultiByte(page,0,v,-1,value,sizeof value,NULL,NULL))) {
        FILE *f=_wfopen(p,L"rb");const int first=f?fgetc(f):EOF,second=f?fgetc(f):EOF;if(f)fclose(f);
        if(first!=0xFF || second!=0xFE)return WritePrivateProfileStringA(names,names+1024,v?value:NULL,names+2048)!=0;
    }
    return WritePrivateProfileStringW(s,k,v,p)!=0;
}
static inline int rr_ini_int(const wchar_t *s,const wchar_t *k,int d,const wchar_t *p) { return (int)GetPrivateProfileIntW(s,k,d,p); }
static inline unsigned long rr_process_id(void) { return GetCurrentProcessId(); }
static inline int rr_flush_file(FILE *f) { return fflush(f)==0 && _commit(_fileno(f))==0; }
static inline int rr_executable_directory(wchar_t *out,size_t cap) {
    DWORD n=GetModuleFileNameW(NULL,out,(DWORD)cap);
    if(!n || n>=cap)return 0;
    wchar_t *slash=wcsrchr(out,L'\\'); if(!slash)return 0; *slash=0;return 1;
}
#else
#define RR_SLASH_W L"/"
#define RR_SLASH "/"
int rr_from_utf8(const char *,wchar_t *,size_t);
int rr_to_utf8(const wchar_t *,char *,size_t);
int rr_exists(const wchar_t *);
int rr_mkdir(const wchar_t *);
FILE *rr_fopen(const wchar_t *,const wchar_t *);
int rr_replace(const wchar_t *,const wchar_t *);
void rr_remove(const wchar_t *);
int rr_copy_new(const wchar_t *,const wchar_t *);
int rr_ini_get(const wchar_t *,const wchar_t *,const wchar_t *,wchar_t *,unsigned,const wchar_t *);
int rr_ini_int(const wchar_t *,const wchar_t *,int,const wchar_t *);
int rr_ini_set(const wchar_t *,const wchar_t *,const wchar_t *,const wchar_t *);
int rr_executable_directory(wchar_t *out,size_t cap);
unsigned long rr_process_id(void);
int rr_flush_file(FILE *);
#endif
static inline int rr_wide_copy(wchar_t *out,size_t cap,const wchar_t *source) {
    size_t n=wcslen(source);if(n>=cap){if(cap)out[0]=0;return ERANGE;}
    memmove(out,source,(n+1)*sizeof(wchar_t));return 0;
}
static inline int rr_wide_append(wchar_t *out,size_t cap,const wchar_t *source) {
    size_t n=wcslen(out);return n<cap?rr_wide_copy(out+n,cap-n,source):ERANGE;
}
static inline int rr_game_data_file(wchar_t *out,size_t cap,const char *subdir,
                                   const char *name,const char *sha,const char *suffix) {
    char tail[2048];wchar_t wide[2048];
    int n=snprintf(tail,sizeof(tail),RR_SLASH "datas" RR_SLASH "%s" RR_SLASH "%s-%.12s%s",subdir,name,sha,suffix);
    return n>0 && n<(int)sizeof(tail) && rr_executable_directory(out,cap) &&
        rr_from_utf8(tail,wide,2048) && rr_wide_append(out,cap,wide)==0;
}
#ifdef __cplusplus
}
#endif
#endif
