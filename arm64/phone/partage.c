/* partage: the kernel of the phone this was made for has no System V shared memory (CONFIG_SYSVIPC is not set), so a program on an X display sends every
   picture through a socket. The display (Termux:X11) also takes a memory given as a file (MIT-SHM 1.2). This library, loaded before
   a program (LD_PRELOAD), gives the System V calls over such files and hands the file to the display. Nothing in the program changes. */
#define _GNU_SOURCE
#include <X11/Xlib.h>
#include <X11/extensions/XShm.h>
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdint.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/shm.h>
#include <unistd.h>
/* the few names of libxcb, libxcb-shm and libX11-xcb used here, so that their headers are not needed */
typedef struct xcb_connection_t xcb_connection_t;
typedef struct { unsigned int sequence; } xcb_void_cookie_t;
typedef uint32_t xcb_shm_seg_t;
xcb_connection_t *XGetXCBConnection(Display *);
int xcb_flush(xcb_connection_t *);
xcb_void_cookie_t xcb_shm_attach_fd(xcb_connection_t *, xcb_shm_seg_t, int32_t, uint8_t);
xcb_void_cookie_t xcb_shm_attach_fd_checked(xcb_connection_t *, xcb_shm_seg_t, int32_t, uint8_t);
#define MAX 256
static struct { int used, fd, dead, maps; size_t size; } part[MAX];
static struct { void *at; int id; } maps[MAX];
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static int known(int id) { return id >= 1 && id <= MAX && part[id - 1].used; }
static void drop(int id) { if (part[id - 1].dead && !part[id - 1].maps) { close(part[id - 1].fd); part[id - 1].used = 0; } }

int shmget(key_t key, size_t size, int flags) {
    (void)flags;
    if (key != IPC_PRIVATE || !size) { errno = ENOENT; return -1; }
    int id = -1, fd = memfd_create("partage", MFD_CLOEXEC);
    if (fd < 0) return -1;
    if (ftruncate(fd, (off_t)size)) { close(fd); return -1; }
    pthread_mutex_lock(&lock);
    for (int i = 0; i < MAX && id < 0; ++i) if (!part[i].used) { part[i].used = 1; part[i].fd = fd; part[i].dead = part[i].maps = 0; part[i].size = size; id = i + 1; }
    pthread_mutex_unlock(&lock);
    if (id < 0) { close(fd); errno = ENOSPC; }
    return id;
}
void *shmat(int id, const void *where, int flags) {
    void *at = (void *)-1; int slot = -1;
    pthread_mutex_lock(&lock);
    for (int i = 0; i < MAX && slot < 0; ++i) if (!maps[i].at) slot = i;
    if (!known(id) || where || slot < 0) errno = EINVAL;
    else {
        at = mmap(NULL, part[id - 1].size, PROT_READ | (flags & SHM_RDONLY ? 0 : PROT_WRITE), MAP_SHARED, part[id - 1].fd, 0);
        if (at == MAP_FAILED) at = (void *)-1; else { maps[slot].at = at; maps[slot].id = id; ++part[id - 1].maps; }
    }
    pthread_mutex_unlock(&lock);
    return at;
}
int shmdt(const void *at) {
    int done = -1;
    pthread_mutex_lock(&lock);
    for (int i = 0; i < MAX && done; ++i) if (maps[i].at && maps[i].at == at) {
        const int id = maps[i].id; munmap(maps[i].at, part[id - 1].size); maps[i].at = NULL; --part[id - 1].maps; drop(id); done = 0;
    }
    pthread_mutex_unlock(&lock);
    if (done) errno = EINVAL;
    return done;
}
int shmctl(int id, int command, struct shmid_ds *facts) {
    int done = 0;
    pthread_mutex_lock(&lock);
    if (!known(id)) done = -1;
    else if (command == IPC_RMID) { part[id - 1].dead = 1; drop(id); }
    else if (command == IPC_STAT && facts) { memset(facts, 0, sizeof *facts); facts->shm_segsz = part[id - 1].size; facts->shm_nattch = (shmatt_t)part[id - 1].maps; }
    pthread_mutex_unlock(&lock);
    if (done) errno = EINVAL;
    return done;
}
static int file_of(int id) { pthread_mutex_lock(&lock); const int fd = known(id) ? fcntl(part[id - 1].fd, F_DUPFD_CLOEXEC, 3) : -1; pthread_mutex_unlock(&lock); return fd; }

xcb_void_cookie_t xcb_shm_attach(xcb_connection_t *c, xcb_shm_seg_t seg, uint32_t id, uint8_t ro) { return xcb_shm_attach_fd(c, seg, file_of((int)id), ro); }
xcb_void_cookie_t xcb_shm_attach_checked(xcb_connection_t *c, xcb_shm_seg_t seg, uint32_t id, uint8_t ro) { return xcb_shm_attach_fd_checked(c, seg, file_of((int)id), ro); }
Bool XShmAttach(Display *d, XShmSegmentInfo *info) {
    const int fd = file_of(info->shmid);
    if (fd < 0) return False;
    info->shmseg = XAllocID(d); XFlush(d);
    xcb_shm_attach_fd(XGetXCBConnection(d), (xcb_shm_seg_t)info->shmseg, fd, info->readOnly ? 1 : 0);
    xcb_flush(XGetXCBConnection(d));
    return True;
}
/* SDL asks for XShmAttach by name in libXext's own handle */
void *dlsym(void *handle, const char *name) {
    static void *(*real)(void *, const char *);
    if (!real) real = (void *(*)(void *, const char *))dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.34");
    if (!real) real = (void *(*)(void *, const char *))dlvsym(RTLD_NEXT, "dlsym", "GLIBC_2.17");
    if (name && !strcmp(name, "XShmAttach")) return (void *)XShmAttach;
    return real ? real(handle, name) : NULL;
}
