/* What the Saturn's player shell asks of its engine, as names and shapes only: enough to compile it where the engine is not (checks.c). */
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
typedef struct SaturnMachine SaturnMachine;
typedef struct SaturnMachineState SaturnMachineState;
typedef struct { uint8_t backup_ram[32768], settings[4]; } SaturnBattery;
typedef struct { const char *engine, *title, *build; } SaturnStateIdentity;
typedef struct { uint64_t interpreted_steps; } SaturnCpuStats;
typedef enum { SH2_STEP_OK } Sh2StepResult;
enum { SATURN_MASTER, SATURN_SLAVE };
enum { SATURN_PAD_A = 1, SATURN_PAD_B = 2, SATURN_PAD_C = 4, SATURN_PAD_X = 8, SATURN_PAD_Y = 16, SATURN_PAD_Z = 32, SATURN_PAD_L = 64, SATURN_PAD_R = 128, SATURN_PAD_START = 256,
       SATURN_PAD_UP = 512, SATURN_PAD_DOWN = 1024, SATURN_PAD_LEFT = 2048, SATURN_PAD_RIGHT = 4096 };
typedef enum { SATURN_TEXTURE_NEAREST, SATURN_TEXTURE_BILINEAR, SATURN_TEXTURE_THREE_POINT } SaturnTextureFilter;
typedef struct { unsigned points; bool halve; SaturnTextureFilter filter; } SaturnFinePicture;
bool saturn_machine_set_fine_picture(SaturnMachine *, SaturnFinePicture);
bool saturn_machine_render_fine_picture(const SaturnMachine *, uint32_t *, size_t, size_t, unsigned *, unsigned *);
bool saturn_machine_render_frame(const SaturnMachine *, uint8_t *, size_t, unsigned *, unsigned *);
Sh2StepResult saturn_machine_run_frame(SaturnMachine *);
void saturn_machine_set_digital_pad(SaturnMachine *, unsigned, bool, uint16_t);
enum { SATURN_GUN_TRIGGER = 1 << 4, SATURN_GUN_START = 1 << 5, SATURN_GUN_LATE_DOTS = 39, SATURN_GUN_LATE_LINES = 7 };
typedef struct { uint16_t across, down; uint8_t pressed, late_dots, late_lines; bool connected, aimed; } SaturnGun;
bool saturn_machine_set_gun(SaturnMachine *, unsigned, SaturnGun);
void saturn_machine_set_audio_sink(SaturnMachine *, void (*)(void *, int16_t, int16_t), void *);
SaturnCpuStats saturn_machine_cpu_stats(const SaturnMachine *, int);
void saturn_machine_sound_cpu_coverage(const SaturnMachine *, uint64_t *, uint64_t *);
void saturn_machine_get_battery(const SaturnMachine *, SaturnBattery *);
bool saturn_machine_load_battery(SaturnMachine *, const SaturnBattery *);
uint64_t saturn_machine_digest(const SaturnMachine *);
SaturnMachineState *saturn_machine_save_state(const SaturnMachine *);
bool saturn_machine_load_state(SaturnMachine *, const SaturnMachineState *);
void saturn_machine_free_state(SaturnMachineState *);
bool saturn_machine_write_state_file(const SaturnMachine *, const SaturnMachineState *, const SaturnStateIdentity *, FILE *);
SaturnMachineState *saturn_machine_read_state_file(SaturnMachine *, const SaturnStateIdentity *, FILE *, const char **);
