#ifndef RR_EMBEDDED_RESOURCES_H
#define RR_EMBEDDED_RESOURCES_H
#include <stddef.h>
#include <SDL.h>
#ifdef __cplusplus
extern "C" {
#endif
#ifdef _WIN32
#include <windows.h>
static inline const void *rr_resource(unsigned id,size_t *size) {
    HRSRC r=FindResourceW(NULL,MAKEINTRESOURCEW(id),MAKEINTRESOURCEW(10));
    if(!r){*size=0;return NULL;}
    *size=SizeofResource(NULL,r);HGLOBAL loaded=LoadResource(NULL,r);
    return loaded?LockResource(loaded):NULL;
}
#else
const void *rr_resource(unsigned id,size_t *size);
#endif
#ifdef __cplusplus
}
#endif
#endif
