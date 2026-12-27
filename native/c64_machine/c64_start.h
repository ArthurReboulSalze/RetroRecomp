/* Retro-Recomp Commodore 64: what the 6510 is doing at the end of a frame while the start command loads (c64_session.cpp, inputs()). Original Retro-Recomp code, MIT.
 *
 * LOAD"NAME",8,1 ends in one of three ways: BASIC waits for a line again (RUN is typed), or the program started by itself, in machine code or in BASIC. The last
 * one never leaves the ROMs and the page zero where a frame ends: BASIC's own line number and the drive tell it. Read from the machine alone, no ROM is looked at.
 * tools/c64_start_selftest.py runs this file on its own, and authored disks with the player's ROMs. */
#ifndef RETRO_C64_START_H
#define RETRO_C64_START_H

#include <stdbool.h>
#include <stdint.h>

typedef struct RrC64Moment {
   uint16_t pc;
   uint8_t sp, port;             /* the port as the 6510 reads it: bits 0 to 2 bank the ROMs */
   bool turning;                 /* the drive's motor */
   const uint8_t *ram;
} RrC64Moment;

enum RrC64Doing {
   RR_C64_ELSEWHERE,             /* the KERNAL or BASIC at work: a load, or between two things */
   RR_C64_AT_READY,              /* BASIC waits for a line, the cursor blinking */
   RR_C64_IN_BASIC,              /* a BASIC program runs and the drive has stopped */
   RR_C64_IN_RAM                 /* machine code that is not the ROMs' */
};

/* The line of the BASIC program that runs, -1 in direct mode (its high byte is $FF there, from the first line typed on). */
static inline int rr_c64_line_of(const uint8_t *ram) { return ram[0x3A] == 0xFF ? -1 : ram[0x39] | ram[0x3A] << 8; }

static inline bool rr_c64_runs_ram(uint16_t pc, uint8_t port) {
   if (pc >= 0xE000) return !(port & 2);
   if (pc >= 0xD000) return !(port & 3);
   if (pc >= 0xC000) return true;
   if (pc >= 0xA000) return (port & 3) != 3;
   return pc >= 0x0200;                                  /* below: CHRGET, which BASIC keeps in page zero, and loaders that sit in the stack page */
}

static inline enum RrC64Doing rr_c64_doing(const RrC64Moment *m) {
   if (rr_c64_runs_ram(m->pc, m->port)) return RR_C64_IN_RAM;
   if (m->pc >= 0xE5CA && m->pc <= 0xE5D6 && m->ram[0xCC] == 0 && (m->port & 7) == 7) {
      /* The KERNAL's input loop. A program's own INPUT waits there too: only BASIC's main loop called it from $A483. */
      const uint8_t *stack = m->ram + 0x100;
      if (rr_c64_line_of(m->ram) < 0 || (stack[(uint8_t)(m->sp + 7)] == 0x85 && stack[(uint8_t)(m->sp + 8)] == 0xA4)) return RR_C64_AT_READY;
   }
   return rr_c64_line_of(m->ram) >= 0 && !m->turning && (m->port & 3) == 3 ? RR_C64_IN_BASIC : RR_C64_ELSEWHERE;
}

#endif
