/* The native steps of a Mega-CD conversion (Retro-Recomp's own code, MIT): each instruction a run observed becomes one C function with its operands as
 * constants, executed by the pinned interpreter's own text (megacd_build.step_body), guarded by the live words at its address.
 *
 *     megacd_steps OBSERVED OUTDIR PARTS
 *
 * OBSERVED: records of 28 bytes, little endian (megacd_machine.c): u8 cpu, u8 words, u16 zero, u32 pc, u16 word[10]. One JSON line on the output. */
#include "m68k_decoder.h"
#include "m68k_validator.h"
#include "m68k_timing.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { uint8_t cpu, count; uint16_t zero; uint32_t pc; uint16_t word[10]; } Record;
static Record *records; static size_t total;
static const Record *current;
static uint8_t fetch(uint32_t a, void *u)
{
    (void)u; uint32_t n = (a - current->pc) / 2;
    uint16_t w = n < 10 ? current->word[n] : 0;
    return (uint8_t)((a & 1) ? w : w >> 8);
}
static int order(const void *a, const void *b)
{
    const Record *x = a, *y = b;
    if (x->cpu != y->cpu) return x->cpu < y->cpu ? -1 : 1;
    if (x->pc != y->pc) return x->pc < y->pc ? -1 : 1;
    return memcmp(x->word, y->word, sizeof x->word);
}
int main(int argc, char **argv)
{
    if (argc != 4) return 2;
    unsigned parts = (unsigned)atoi(argv[3]);
    FILE *f = fopen(argv[1], "rb");
    if (!f) return 2;
    fseek(f, 0, SEEK_END); total = (size_t)ftell(f) / sizeof(Record); fseek(f, 0, SEEK_SET);
    records = malloc(total * sizeof(Record));
    if (!records || fread(records, sizeof(Record), total, f) != total) return 2;
    fclose(f);
    qsort(records, total, sizeof(Record), order);
    char path[1024];
    FILE *out = NULL, *index = NULL;
    snprintf(path, sizeof path, "%s/steps_index.c", argv[2]);
    index = fopen(path, "wb");
    if (!index) return 2;
    fprintf(index, "#include \"machine.h\"\n");
    size_t kept = 0, skipped = 0, per = total / parts + 1;
    uint8_t *ok = calloc(total, 1);
    uint32_t *cost = calloc(total, sizeof *cost);
    for (size_t i = 0; i < total; ++i) {
        if (i % per == 0) {
            if (out) fclose(out);
            snprintf(path, sizeof path, "%s/steps_%03u.c", argv[2], (unsigned)(i / per));
            out = fopen(path, "wb");
            if (!out) return 2;
            fprintf(out, "#include \"megacd_step_body.h\"\n");
        }
        current = &records[i];
        GenesisRom view; memset(&view, 0, sizeof view); view.rom_size = UINT32_MAX; view.read8_override = fetch;
        M68KInstr ins;
        /* Illegal, privileged-model and unfinished forms stay with the counted floor; so does an instruction whose words go past the last address:
         * the engine refuses a whole module for one entry like that. */
        if (current->pc + 2u * current->count > 0x1000000u ||
            !m68k_decode_68000(&view, current->pc, &ins) || m68k_validate(&ins, NULL) != M68K_LEGAL || ins.mnemonic == MN_ILLEGAL ||
            ins.word_count != current->count) { ++skipped; continue; }
        unsigned cycles = m68k_68000_nominal_cycles(&ins);
        fprintf(out, "void rr_n%zu(M68kStepContext *c){static const M68KInstr I={0x%Xu,%d,%d,{", i, ins.addr, (int)ins.mnemonic, (int)ins.size);
        for (int n = 0; n < M68K_MAX_WORDS; ++n) fprintf(out, "%s%u", n ? "," : "", n < ins.word_count ? ins.words[n] : 0u);
        fprintf(out, "},%d,%uu,%d,%d,%d,0x%Xu,0x%Xu,%d,%d,%d,%d};run_decoded(c,&I,%uu);}\n", ins.word_count, ins.byte_length, ins.src_ea, ins.dst_ea, ins.reg,
                ins.imm32, ins.target_addr, ins.has_target, ins.dst_is_ea, ins.predec_mem_form, ins.mem_shift, cycles);
        fprintf(index, "extern void rr_n%zu(M68kStepContext *);\n", i);
        ok[i] = 1; cost[i] = cycles ? cycles : 4; ++kept;
    }
    if (!out || fclose(out)) return 2;
    /* One module holds each pc once: the k-th variant of a pc goes to module k. */
    for (unsigned cpu = 0; cpu < 2; ++cpu) {
        unsigned most = 0;
        for (size_t i = 0; i < total;) {
            size_t j = i; unsigned n = 0;
            while (j < total && records[j].cpu == records[i].cpu && records[j].pc == records[i].pc) { n += ok[j]; ++j; }
            if (records[i].cpu == cpu && n > most) most = n;
            i = j;
        }
        for (unsigned k = 0; k < most; ++k) {
            fprintf(index, "static const M68kStepEntry e%u_%u[]={\n", cpu, k);
            size_t entries = 0;
            for (size_t i = 0; i < total;) {
                size_t j = i; unsigned n = 0;
                while (j < total && records[j].cpu == records[i].cpu && records[j].pc == records[i].pc) {
                    if (ok[j]) { if (n == k && records[j].cpu == cpu) {
                        fprintf(index, "{0x%Xu,{", records[j].pc);
                        for (unsigned w = 0; w < 11; ++w) fprintf(index, "%s%u", w ? "," : "", w < records[j].count ? records[j].word[w] : 0u);
                        fprintf(index, "},%u,%u,rr_n%zu},\n", records[j].count, cost[j], j); ++entries; } ++n; }
                    ++j;
                }
                i = j;
            }
            fprintf(index, "};\nstatic const M68kStepModule m%u_%u={\"observed\",0,0x1000000,0,e%u_%u,%zu};\n", cpu, k, cpu, k, entries);
        }
        fprintf(index, "static const M68kStepModule *const modules%u[]={", cpu);
        for (unsigned k = 0; k < most; ++k) fprintf(index, "&m%u_%u,", cpu, k);
        fprintf(index, "0};\nenum { COUNT%u=%u };\n", cpu, most);
    }
    fprintf(index, "const SegaCDNativeProgram rr_megacd_program={modules0,modules1,COUNT0,COUNT1,0};\n");
    if (fclose(index)) return 2;
    printf("{\"observed\": %zu, \"native\": %zu, \"interpreter\": %zu}\n", total, kept, skipped);
    return 0;
}
