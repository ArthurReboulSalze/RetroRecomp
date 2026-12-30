"""Our fixes to the pinned Game Boy Advance engine, as anchored text replacements (docs/UPSTREAMS.md).

Each entry is `(file under the engine, old text, new text, note)`, written with LF line ends (the staged copy is LF). `old text`
must occur exactly once in the pinned file: an engine whose text moved is refused (`gba_engine.stage`), never patched blindly, and
a bump of the pin re-checks every anchor. The set is part of the identity of the recompiler and of every game built with it
(`gba_engine.patch_digest`).

A fix belongs here when it is a general cause (a hardware behaviour, a rule of the CPU), found by an authored test or a vector,
never a case of one game. Each one is offered upstream to its author when that makes sense; the maintainer posts.
"""
from __future__ import annotations

HARDWARE_NOTES = "bus and memory behaviours found with the authored test ROMs (jsmolka gba-tests, MIT)"

# Files of ours the staged copy gains: (path under the engine, name of our file under native/).
ADDED_FILES: tuple[tuple[str, str], ...] = (('src/runtime/rr_driver.h', 'gba_driver.h'),)

PATCHES: tuple[tuple[str, str, str, str], ...] = (
    # Hardware found with the authored test ROMs (jsmolka gba-tests, MIT): the VRAM mirror, the 8-bit save bus, byte stores to
    # video memory (a development trial: 5 failing authored ROMs passed, the other 6 kept their result).
    ('src/gba/gba_memory.cpp',
     '            return static_cast<std::size_t>(addr & 0x1FFFFu);\n        }',
     '            // The 32 KB above the first 64 KB (0x06018000..0x0601FFFF) is\n            // the upper 32 KB of VRAM again (GBATEK "GBA Memory Map").\n            std::size_t off = static_cast<std::size_t>(addr & 0x1FFFFu);\n            if (off >= 0x18000u) off -= 0x8000u;\n            return off;\n        }',
     'VRAM: fold 0x18000..0x1FFFF onto 0x10000..0x17FFF'),
    ('src/gba/gba_bus.cpp',
     '            log_unmapped(addr, 0, false, 1);\n            return 0;\n        case Region::OpenBus:',
     '            // No save chip: the open 8-bit save bus reads as 0xFF.\n            log_unmapped(addr, 0, false, 1);\n            return 0xFF;\n        case Region::OpenBus:',
     'save window read8 without chip -> 0xFF'),
    ('src/gba/gba_bus.cpp',
     '            log_unmapped(addr, 0, false, 2);\n            return 0;\n        case Region::OpenBus:',
     '            log_unmapped(addr, 0, false, 2);\n            return 0xFFFF;\n        case Region::OpenBus:',
     'save window read16 without chip -> 0xFFFF'),
    ('src/gba/gba_bus.cpp',
     '            log_unmapped(addr, 0, false, 4);\n            return 0;\n        case Region::OpenBus:',
     '            log_unmapped(addr, 0, false, 4);\n            return 0xFFFFFFFFu;\n        case Region::OpenBus:',
     'save window read32 without chip -> 0xFFFFFFFF'),
    ('src/gba/gba_bus.cpp',
     '            if (save_.sram_enabled()) {\n                save_.sram_write(static_cast<uint32_t>(off),\n                                 static_cast<uint8_t>(v & 0xFF));\n                return;\n            }\n            if (save_.flash_enabled()) {\n                save_.flash_write(static_cast<uint32_t>(off),\n                                  static_cast<uint8_t>(v & 0xFF));\n                return;\n            }\n            log_unmapped(addr, v, true, 2);',
     '            // The save bus is 8 bits wide: a halfword store writes one byte,\n            // the lane selected by the low address bit, at the unaligned address.\n            if (save_.sram_enabled()) {\n                save_.sram_write(static_cast<uint32_t>(off),\n                                 static_cast<uint8_t>(v >> (8u * (addr & 1u))));\n                return;\n            }\n            if (save_.flash_enabled()) {\n                save_.flash_write(static_cast<uint32_t>(off),\n                                  static_cast<uint8_t>(v >> (8u * (addr & 1u))));\n                return;\n            }\n            log_unmapped(addr, v, true, 2);',
     'save write16: byte lane by address bit 0'),
    ('src/gba/gba_bus.cpp',
     '            if (save_.sram_enabled()) {\n                save_.sram_write(static_cast<uint32_t>(off),\n                                 static_cast<uint8_t>(v & 0xFF));\n                return;\n            }\n            if (save_.flash_enabled()) {\n                save_.flash_write(static_cast<uint32_t>(off),\n                                  static_cast<uint8_t>(v & 0xFF));\n                return;\n            }\n            log_unmapped(addr, v, true, 4);',
     '            // 8-bit save bus: a word store writes the byte of the lane\n            // selected by the two low address bits, at the unaligned address.\n            if (save_.sram_enabled()) {\n                save_.sram_write(static_cast<uint32_t>(off),\n                                 static_cast<uint8_t>(v >> (8u * (addr & 3u))));\n                return;\n            }\n            if (save_.flash_enabled()) {\n                save_.flash_write(static_cast<uint32_t>(off),\n                                  static_cast<uint8_t>(v >> (8u * (addr & 3u))));\n                return;\n            }\n            log_unmapped(addr, v, true, 4);',
     'save write32: byte lane by address bits 1..0'),
    ('src/gba/gba_bus.cpp',
     '        case Region::Pal:   pal_[off]   = v; return;\n        case Region::Vram:\n            if (off < vram_.size()) {\n                vram_[off] = v;\n#if defined(GBARECOMP_NATIVE_DRAW_JOBS)\n                if (draw_memory_ && !draw_vram_alias_exposed_) draw_memory_->mark(off, 1);\n#endif\n            }\n            return;\n        case Region::Oam:   oam_[off] = v; return;\n        case Region::Bios:',
     '        case Region::Pal:\n            // Byte stores to palette RAM write the byte to both halves of\n            // the aligned halfword (GBATEK "GBA LCD Video Memory").\n            store_u16(&pal_[off & ~std::size_t{1}], static_cast<uint16_t>(v * 0x0101u));\n            return;\n        case Region::Vram: {\n            // Byte stores reach VRAM only in the BG area (below 0x10000, or\n            // 0x14000 in bitmap modes 3-5), as a duplicated halfword; the OBJ\n            // area ignores them. OAM ignores byte stores altogether.\n            const std::size_t bg_end = (io_dispatch_.raw()[0] & 7u) >= 3u ? 0x14000u : 0x10000u;\n            if (off < bg_end) {\n                const std::size_t even = off & ~std::size_t{1};\n                store_u16(&vram_[even], static_cast<uint16_t>(v * 0x0101u));\n#if defined(GBARECOMP_NATIVE_DRAW_JOBS)\n                if (draw_memory_ && !draw_vram_alias_exposed_) draw_memory_->mark(even, 2);\n#endif\n            }\n            return;\n        }\n        case Region::Oam:   return;\n        case Region::Bios:',
     'write8: palette/VRAM byte stores as duplicated halfword, OBJ VRAM and OAM ignored'),
    ('external/arm-recomp-core/profiles/armv4t_gba/arm_codegen.cpp',
     '                body << indent << "bus_write_u32(" << ea_var << " & ~3u, "\n                     << val_expr << ");\\n";',
     '                // The save window (0x0E000000 and above) is an 8-bit bus that\n                // keeps the low address bits to pick the stored byte lane;\n                // every other region sees the aligned address.\n                body << indent << "bus_write_u32(" << ea_var << " >= 0x0E000000u ? "\n                     << ea_var << " : " << ea_var << " & ~3u, "\n                     << val_expr << ");\\n";',
     'codegen STR: keep low address bits for the save window'),
    ('external/arm-recomp-core/profiles/armv4t_gba/arm_codegen.cpp',
     '                body << indent << "bus_write_u16(" << ea_var << " & ~1u, (uint16_t)("\n                     << val_expr << " & 0xFFFFu));\\n";',
     '                body << indent << "bus_write_u16(" << ea_var << " >= 0x0E000000u ? "\n                     << ea_var << " : " << ea_var << " & ~1u, (uint16_t)("\n                     << val_expr << " & 0xFFFFu));\\n";',
     'codegen STRH: keep low address bit for the save window'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '                    case IrOp::STR:  bus.write32(effective_addr & ~3u, val); break;\n                    case IrOp::STRB: bus.write8 (effective_addr, val & 0xFFu); break;\n                    case IrOp::STRH: bus.write16(effective_addr & ~1u, val & 0xFFFFu); break;',
     '                    // Save window (>= 0x0E000000): 8-bit bus, low address bits kept.\n                    case IrOp::STR:\n                        bus.write32(effective_addr >= 0x0E000000u ? effective_addr\n                                                                  : effective_addr & ~3u, val);\n                        break;\n                    case IrOp::STRB: bus.write8 (effective_addr, val & 0xFFu); break;\n                    case IrOp::STRH:\n                        bus.write16(effective_addr >= 0x0E000000u ? effective_addr\n                                                                  : effective_addr & ~1u,\n                                    val & 0xFFFFu);\n                        break;',
     'interpreter STR/STRH: same rule'),
    # cpu
    ('external/arm-recomp-core/profiles/armv4t_gba/arm_codegen.cpp',
     '    bool spsr_restore_test = ins.set_flags && (ins.rd == 15) && is_test;',
     '    bool spsr_restore_test = ins.set_flags && (ins.rd == 15) && is_test && !ins.thumb;',
     'codegen: no SPSR->CPSR restore for Thumb CMP PC, Rm'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '            bool excpt_return =',
     '            bool excpt_return = (i.op != IrOp::TST && i.op != IrOp::TEQ) &&',
     'interpreter: a logical test op is not an exception return'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '            bool excpt_return_arith =',
     '            bool excpt_return_arith = (i.op != IrOp::CMP && i.op != IrOp::CMN) &&',
     'interpreter: an arithmetic test op is not an exception return'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '                (i.op == IrOp::TST || i.op == IrOp::TEQ) &&',
     '                !i.thumb && (i.op == IrOp::TST || i.op == IrOp::TEQ) &&',
     'interpreter: no SPSR restore in Thumb (logical tests)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '                (i.op == IrOp::CMP || i.op == IrOp::CMN) &&',
     '                !i.thumb && (i.op == IrOp::CMP || i.op == IrOp::CMN) &&',
     'interpreter: no SPSR restore in Thumb (CMP hi-register form)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '    // Save CPSR into SPSR_irq.',
     '    if (cpu.cpsr.mode == static_cast<uint8_t>(Mode::FIQ)) {  // FIQ R8-R12 are banked\n        for (int i = 0; i < 5; ++i) { cpu.r8_12_fiq[i] = cpu.R[8 + i]; cpu.R[8 + i] = cpu.r8_12_user[i]; }\n    }\n    // Save CPSR into SPSR_irq.',
     'interpreter: enter_irq swaps the FIQ R8-R12 bank'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '    cpu.banked_spsr[Bank_Supervisor] = cpsr_u32;',
     '    if (cpu.cpsr.mode == static_cast<uint8_t>(Mode::FIQ)) {  // FIQ R8-R12 are banked\n        for (int i = 0; i < 5; ++i) { cpu.r8_12_fiq[i] = cpu.R[8 + i]; cpu.R[8 + i] = cpu.r8_12_user[i]; }\n    }\n    cpu.banked_spsr[Bank_Supervisor] = cpsr_u32;',
     'interpreter: enter_swi swaps the FIQ R8-R12 bank'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '                uint32_t rm_val = cpu.R[i.mem.reg_offset.rm];',
     '                uint32_t rm_val = read_reg(cpu, i.mem.reg_offset.rm, i);',
     'interpreter: register offset Rm = R15 reads the pipeline value, like the generated code'),
    # Runtime: the guest call-return entries a finished IRQ handler pushed were never dropped, so a game whose mainline sat a
    # few entries below the fixed 1,024 aborted inside its next interrupt (one cartridge of the four of the engine trial, after
    # about 850 frames with scripted input). A general cause: the handler's frames are dead once it has executed its iret.
    ('src/armv4t/runtime_arm.cpp',
     '    uint32_t saved_floor   = g_call_return_floor;\n    g_call_return_floor    = g_call_return_depth;\n    if (g_resumable_context) {',
     '    uint32_t saved_floor   = g_call_return_floor;\n    const uint32_t entry_call_depth = g_call_return_depth;\n    g_call_return_floor    = g_call_return_depth;\n    if (g_resumable_context) {',
     'runtime_irq: remember the call-return depth at entry'),
    ('src/armv4t/runtime_arm.cpp',
     "    g_irq_iret_depth = saved_iret;  // restore an enclosing IRQ's expectation\n    g_call_return_floor = saved_floor;\n    --g_irq_nest_depth;\n}",
     "    g_irq_iret_depth = saved_iret;  // restore an enclosing IRQ's expectation\n    g_call_return_floor = saved_floor;\n    // The handler has executed its iret: every guest call-return entry it pushed is dead (its host frames are gone).\n    // Left in place they pile up, one or more per interrupt, until the fixed stack overflows at the next IRQ.\n    if (g_call_return_depth > entry_call_depth) {\n        g_call_return_depth = entry_call_depth;\n        clamp_call_return_hostless();\n    }\n    --g_irq_nest_depth;\n}",
     'runtime_irq: drop the call-return entries of a finished handler'),
    # Timing: the interpreter charged an instruction's own opcode fetch with the wait states in force AFTER it ran, the generated
    # code with those in force before it; they differ by a cycle on the store that changes WAITCNT, and every later cycle count
    # (and any code that polls the scanline) moved with it. The generated code follows the hardware (the opcode was already
    # fetched), so the interpreter is brought to it.
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '    uint32_t mem_cycles = 0;\n    uint32_t extra_cycles = 0;\n',
     '    uint32_t mem_cycles = 0;\n    uint32_t extra_cycles = 0;\n    // The opcode of this instruction was fetched under the wait states in force before it ran: a store to WAITCNT changes\n    // the waits of the fetches after it, not of this one (the generated code reads them before the instruction too).\n    const uint32_t fetch_wait_s = bus.code_wait(i.pc, i.thumb, true);\n    const uint32_t fetch_wait_n = bus.code_wait(i.pc, i.thumb, false);\n',
     'interpreter: remember the opcode-fetch waits before the instruction runs'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '        const uint32_t fetch_s = bus.code_wait(i.pc, i.thumb, true);\n        const bool fetch_n = next_fetch_nonsequential(i.op);\n        c += fetch_n ? bus.code_wait(i.pc, i.thumb, false) : fetch_s;\n',
     '        const bool fetch_n = next_fetch_nonsequential(i.op);\n        c += fetch_n ? fetch_wait_n : fetch_wait_s;\n',
     'interpreter: charge the opcode fetch with the waits of before the instruction'),
    # Input: a scripted key word of a headless run reaches the machine at one cycle in every mode (see the comment of the text).
    ('src/runtime/runtime.cpp',
     '    if (input_replay_requested) apply_input_replay();\n    if (args.window) pump_host_input();\n',
     '    if (input_replay_requested) apply_input_replay();\n    if (args.window) pump_host_input();\n    // A scripted key word of a headless run is applied inside the VBlank tick, at the same machine cycle in the generated code\n    // and in the interpreter. Applied between two dispatches it took effect at different cycles in the two (the generated code\n    // runs to the next VBlank unwind, the interpreter checks after every instruction), so a game that polls KEYINPUT around\n    // the VBlank read different keys and the two runs diverged without any difference in the CPU.\n    // A clock cartridge (the Seiko RTC of the Pokémon games) reads the host\'s wall clock, and the interpreter replay lasts a hundred\n    // times longer than the generated code\'s run, so the two saw different seconds and a game that shows the time differed by a\n    // frame without any difference in the CPU. The checks start the clock from a fixed time and advance it with the guest\'s cycles.\n    const char* rtc_guest_epoch = std::getenv("GBARECOMP_RTC_GUEST_EPOCH");\n    auto apply_guest_clock = [&]() {\n        if (rtc_guest_epoch && bus.rtc().active())\n            bus.rtc().set_diagnostic_host_seconds(std::strtoll(rtc_guest_epoch, nullptr, 10) + static_cast<long long>(g_runtime_cycles / 16777216ull));\n    };\n    apply_guest_clock();\n    // The state of the machine at the first VBlank after the frame counter reaches the limit of a bounded run, printed once: the same\n    // machine cycle in the generated code and in the interpreter (the two leave a run at different points of that VBlank, so the end\n    // of a run is no common point). A hash of work RAM, IWRAM, VRAM, OAM, palette and I/O registers, one of the CPU registers.\n    const bool vblank_snapshot = std::getenv("GBARECOMP_VBLANK_SNAPSHOT") != nullptr && args.frames >= 0;\n    bool snapshot_taken = false;\n    auto take_snapshot = [&]() {\n        if (!vblank_snapshot || snapshot_taken) return;\n        if (ppu.frame_count() - headless_base_frame < static_cast<uint64_t>(args.frames)) return;\n        snapshot_taken = true;\n        uint64_t mem = 1469598103934665603ull, cpu = 1469598103934665603ull;\n        auto mix = [](uint64_t& state, const void* data, size_t size) {\n            const uint8_t* bytes = static_cast<const uint8_t*>(data);\n            for (size_t i = 0; i < size; ++i) { state ^= bytes[i]; state *= 1099511628211ull; }\n        };\n        mix(mem, bus.ewram_ptr(), 256 * 1024);\n        mix(mem, bus.iwram_ptr(), 32 * 1024);\n        mix(mem, bus.vram_read_view().data(), 96 * 1024);\n        mix(mem, bus.oam_ptr(), 1024);\n        mix(mem, bus.pal_ptr(), 1024);\n        mix(mem, bus.io().raw(), 0x400);\n        for (int r = 0; r < 16; ++r) mix(cpu, &g_cpu.R[r], sizeof g_cpu.R[r]);\n        mix(cpu, &g_cpu.cpsr, sizeof g_cpu.cpsr);\n        std::printf("vblank_snapshot frame=%llu cycles=%llu mem=%016llx cpu=%016llx audio=%016llx audio_samples=%llu\\n", static_cast<unsigned long long>(ppu.frame_count()),\n                    static_cast<unsigned long long>(g_runtime_cycles), static_cast<unsigned long long>(mem), static_cast<unsigned long long>(cpu),\n                    static_cast<unsigned long long>(bus.audio().audio_hash()), static_cast<unsigned long long>(bus.audio().samples_generated()));\n        std::fflush(stdout);\n    };\n    if ((input_replay_requested || rtc_guest_epoch || vblank_snapshot) && !args.window)\n        runtime_set_vblank_input_hook([&]() { apply_input_replay(); apply_guest_clock(); take_snapshot(); });\n',
     'headless input replay: apply the key word inside the VBlank tick (deterministic in both execution modes); guest-timed RTC for the checks'),
    ('src/runtime/runtime.cpp',
     '            if (!(args.window && diag.recording())) apply_input_replay();\n',
     '            if (args.window && !diag.recording()) apply_input_replay();\n',
     'headless input replay: no application between dispatches'),
    # The end of a bounded headless run: the generated code leaves at the first yield point of the first VBlank after the frame counter
    # reaches the limit (frame `limit` drawn and latched), the interpreter left as the counter changed, a whole frame earlier. On an
    # animated screen the two final pictures differed by one step with equal CPU state. The interpreter now waits for the same VBlank.
    ('src/runtime/runtime.cpp',
     '    const uint64_t headless_base_frame = ppu.frame_count();\n',
     '    const uint64_t headless_base_frame = ppu.frame_count();\n    bool interp_stop_armed = false;                  // the interpreter\'s end of a bounded run waits for the next VBlank\n    unsigned long long interp_stop_vblanks = 0;\n',
     'bounded run: state of the interpreter\'s stop on the first VBlank after the limit'),
    ('src/runtime/runtime.cpp',
     '        if (!args.window && args.frames >= 0 &&\n            ppu.frame_count() - headless_base_frame >=\n                static_cast<uint64_t>(args.frames)) {\n            break;\n        }\n    }\n',
     '        if (!args.window && args.frames >= 0 &&\n            ppu.frame_count() - headless_base_frame >=\n                static_cast<uint64_t>(args.frames)) {\n            // Both modes end on the same event, the first VBlank after the counter reached the limit. With the snapshot that VBlank is\n            // the one where the state was taken: the generated code can come back to this loop between the frame wrap and that VBlank\n            // (a function that returns), and a machine waiting in HALT goes through the wake-up inside one step, so the counter alone\n            // ends the run too early in one mode or a frame too late in the other.\n            if (vblank_snapshot) { if (snapshot_taken) break; }\n            else if (!g_force_interp) break;\n            else {\n                if (!interp_stop_armed) { interp_stop_armed = true; interp_stop_vblanks = g_runtime_vblank_starts; }\n                if (g_runtime_vblank_starts != interp_stop_vblanks) break;\n            }\n        }\n    }\n',
     'bounded run: the interpreter ends on the first VBlank after the limit, as the generated code does'),
    # The bridge through the interpreter: a game whose own loop is code the generated functions do not cover (a routine run from RAM, Golden Sun)
    # stays in one bridge for as long as the game runs, so a fixed length cannot be what stops it. What stops it is no progress: at each VBlank
    # the work RAM is hashed, and a hash different from the one of the VBlank before restarts the count of the cap. A bridge whose work RAM
    # never changes for the cap (200 million interpreted instructions) is still stopped and named.
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '    std::uint64_t iters = 0;\n    std::uint64_t bridged_insns = 0;\n',
     '    std::uint64_t iters = 0;\n    std::uint64_t bridged_insns = 0;\n    unsigned long long progress_vblank = g_runtime_vblank_starts;\n    std::uint64_t progress_signature = 0;\n    bool progress_known = false;\n    unsigned long long yield_seen = ~0ull;\n    bool yielded = false;\n',
     'bridge: state of the no-progress rule (work RAM hashed at each VBlank)'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '        if (++iters > cap) {\n',
     '        if (max_instrs == 0u && bus != nullptr && g_runtime_vblank_starts != progress_vblank) {\n            progress_vblank = g_runtime_vblank_starts;\n            std::uint64_t signature = 1469598103934665603ull;\n            const std::uint8_t* regions[2] = {bus->ewram_ptr(), bus->iwram_ptr()};\n            const std::size_t sizes[2] = {256u * 1024u, 32u * 1024u};\n            for (int region = 0; region < 2; ++region)\n                for (std::size_t i = 0; i < sizes[region]; ++i) { signature ^= regions[region][i]; signature *= 1099511628211ull; }\n            if (!progress_known || signature != progress_signature) iters = 0;     // the machine moved: the count starts again\n            progress_signature = signature;\n            progress_known = true;\n        }\n        if (++iters > cap) {\n',
     'bridge: the cap counts instructions since the work RAM last changed at a VBlank, not the length of the bridge'),
    # A bounded run (a check of a conversion) must end on the same event in a bridge as in the generated code: the first yield point
    # (user or system mode, no interrupt in service) after the VBlank where the state was taken. Without it a game whose own loop is bridged
    # never gives the hand back and the run never ends.
    ('src/runtime/runtime_arm_default_aborts.cpp',
     'extern "C" uint32_t g_bridge_max_call_depth = 0;\n',
     'extern "C" uint32_t g_bridge_max_call_depth = 0;\nstd::function<void()> g_runtime_bridge_idle;      // the runner\'s wait in HALT, for a bridge (retro-recomp)\n',
     'bridge: the runner\'s wait in HALT, defined for a bridge'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '        if (max_instrs == 0u && bus != nullptr && g_runtime_vblank_starts != progress_vblank) {\n',
     '        if (max_instrs == 0u && g_runtime_vblank_starts != yield_seen && g_irq_nest_depth == 0u && (cpu.cpsr.mode == 0x10u || cpu.cpsr.mode == 0x1Fu)) {\n            yield_seen = g_runtime_vblank_starts;\n            if (runtime_should_yield()) { yielded = true; break; }      // the generated code\'s yield point: the runner takes over and re-dispatches this address\n        }\n        if (max_instrs == 0u && bus != nullptr && g_runtime_vblank_starts != progress_vblank) {\n',
     'bridge: the VBlank yield point of the generated code (the player\'s frame step, a bounded run, the windowed presentation)'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '    g_interp_insns += bridged_insns;\n\n    // ── (4) Write back + pop the returned frame',
     '    g_interp_insns += bridged_insns;\n\n    if (yielded) {\n        gbarecomp::store_interp_into_arm_cpu(cpu, g_cpu);\n        bus->set_bios_access_enabled(g_cpu.R[15] < 0x00004000u);\n        return 1;       // left at a yield point, as the generated code does: the call-return stack stays as it was and the runner re-dispatches R15\n    }\n\n    // ── (4) Write back + pop the returned frame',
     'bridge: leaving at the yield point'),
    ('src/runtime/runtime.cpp',
     'extern "C" unsigned long long g_runtime_irq_entries;\n\n// Present-in-place hook setter',
     'extern "C" unsigned long long g_runtime_irq_entries;\nextern std::function<void()> g_runtime_bridge_idle;\n\n// Present-in-place hook setter',
     'bridge: declaration of the idle hook'),
    # A bridge through the interpreter must wait in HALT as the runner does. The runner idles before every dispatch while the machine is halted;
    # the interpreter's own loop does the same. The bridge did neither: a BIOS routine that wrote HALTCNT was unwound by the generated code's
    # yield, and the bridge went on with the next instruction of the game while the machine should have been waiting for its interrupt, so
    # the game ran ahead of the interrupt (Golden Sun, whose main loop is a bridge).
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '#include <filesystem>\n',
     '#include <filesystem>\n#include <functional>\n',
     'bridge: header of the idle hook'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '        if (!irq_cont && (cpu.R[15] & ~1u) == stop_pc) break;\n',
     '        if (max_instrs == 0u && g_runtime_bridge_idle && bus->io().halted()) {\n            if (cpu.R[15] < 0x00004000u) bus->latch_bios_prefetch(cpu.R[15], cpu.thumb);\n            g_runtime_bridge_idle();                // the machine waits in HALT, then the interrupt is taken, as in the runner\n            gbarecomp::load_arm_cpu_into_interp(g_cpu, cpu);\n        }\n        if (!irq_cont && (cpu.R[15] & ~1u) == stop_pc) break;\n',
     'bridge: wait in HALT as the runner does'),
    ('src/runtime/runtime.cpp',
     '    auto sync_frame_counter = [&]() {\n        vblank_count = ppu.frame_count();\n    };\n',
     '    auto sync_frame_counter = [&]() {\n        vblank_count = ppu.frame_count();\n    };\n    g_runtime_bridge_idle = [&]() {\n        uint32_t idle_budget = gba::GbaPpu::kCyclesPerFrame;\n        while (bus.io().halted() && idle_budget != 0) idle_budget -= pump_idle(idle_budget);\n    };\n',
     'bridge: the runner\'s wait in HALT, offered to a bridge'),
    # Code a game copies into work RAM (Golden Sun runs a loop of its own from EWRAM) can only be matched with its source in the cartridge
    # if the probe dumps that RAM too: the engine writes the IWRAM at the end of a run, this one writes the EWRAM the same way.
    ('src/runtime/runtime.cpp',
     '        if (const char* iw = std::getenv("GBARECOMP_IWRAM_DUMP")) {\n',
     '        if (const char* ew = std::getenv("GBARECOMP_EWRAM_DUMP")) {\n            std::ofstream dump(ew, std::ios::binary | std::ios::trunc);\n            dump.write(reinterpret_cast<const char*>(bus.ewram_ptr()), 256 * 1024);\n            if (dump) std::printf("ewram_dump_saved path=\\"%s\\" bytes=262144\\n", ew);\n        }\n        if (const char* iw = std::getenv("GBARECOMP_IWRAM_DUMP")) {\n',
     'the end of a run can also dump the EWRAM'),
    # The work RAM at the end of a run is not the work RAM at the time of the miss: a game that swaps routines in the same place leaves
    # only the last one. With GBARECOMP_MISS_BYTES set, the first time a RAM address is reached with no generated function (and each time
    # its bytes are another routine's: different from every version already written outside the words that have taken eight different
    # values, up to 256 versions; a routine whose caller writes arguments into its literal pool stays one version per code shape) the probe writes the 1,024 bytes found there, so that the converter can look for their source.
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '    record_and_log_miss(entry_pc, entry_thumb);\n    if (gbarecomp::overlay_request_compile(entry_pc, entry_thumb) &&',
     '    rr_sample_ram_bytes(entry_pc);\n    record_and_log_miss(entry_pc, entry_thumb);\n    if (gbarecomp::overlay_request_compile(entry_pc, entry_thumb) &&',
     'the probe records the bytes found at a RAM address when it is first reached with no generated function (through the helper rr_sample_ram_bytes)'),
    ('src/runtime/runtime.cpp',
     '    runtime_set_host_service_hook(nullptr);\n    frame_phase.dump();',
     '    runtime_set_host_service_hook(nullptr);\n    g_runtime_bridge_idle = nullptr;\n    frame_phase.dump();',
     'bridge: the idle hook ends with the run'),
    # The player: the host kit drives the machine one frame at a time (native/gba_driver.h), with the cartridge and the system ROM linked in.
    ('src/runtime/runtime.cpp',
     '#include "runtime.h"\n',
     '#include "runtime.h"\n#include "rr_driver.h"\n',
     'runtime.cpp: include the player seam'),
    ('src/runtime/runtime.cpp',
     'void runtime_set_vblank_input_hook(std::function<void()>);\n',
     'void runtime_set_vblank_input_hook(std::function<void()>);\n\nnamespace gbarecomp {\nint (*g_rr_driver)(const RrDriverApi&) = nullptr;\nRrEmbedded g_rr_embedded_bios;\nRrEmbedded g_rr_embedded_rom;\n}  // namespace gbarecomp\n',
     'runtime.cpp: the player seam (driver and embedded images), null for the probe host'),
    ('src/runtime/runtime.cpp',
     '    if (args.tcp_port > 0) {\n        // ── Free-run threading model',
     '    if (g_rr_driver) {\n        // The Retro-Recomp player: the host kit owns the loop and asks for one frame at a time. The machine is built, the saves\n        // are loaded, the generated code is linked; what the window loop does around it (pacing, presentation, the battery\n        // flush, the exit) is the player\'s, through this table.\n        RrDriverApi api;\n        const char* rtc_guest_epoch = std::getenv("GBARECOMP_RTC_GUEST_EPOCH");\n        auto guest_clock = [&]() {\n            if (rtc_guest_epoch && bus.rtc().active())\n                bus.rtc().set_diagnostic_host_seconds(std::strtoll(rtc_guest_epoch, nullptr, 10) + static_cast<long long>(g_runtime_cycles / 16777216ull));\n        };\n        guest_clock();\n        api.step_frame = [&]() { guest_clock(); return step_frame(); };\n        api.set_keyinput = [&](uint16_t keys) { bus.io().set_keyinput(keys); };\n        api.picture = [&](int* width, int* height) -> const uint8_t* {\n            *width = static_cast<int>(ppu.render_width());\n            *height = static_cast<int>(ppu.render_height());\n            return ppu.latched_framebuffer();\n        };\n        api.drain_audio = [&](int16_t* out, size_t capacity, uint32_t* rate) -> size_t {\n            uint32_t block_rate = 0;\n            const size_t count = bus.audio().drain_sample_block(out, capacity, block_rate);\n            *rate = block_rate;\n            return count;\n        };\n        api.save_state = [&](std::vector<uint8_t>& bytes, std::string& error) { return do_savestate_save_bytes(bytes, error); };\n        api.load_state = [&](const std::vector<uint8_t>& bytes, std::string& error) { return do_savestate_load_bytes(bytes, error); };\n        api.flush_save = [&]() { return flush_save() != SaveFlush::Failed; };\n        api.save_dirty = [&]() { return bus.save().dirty(); };\n        api.interpreted_instructions = [&]() { return static_cast<uint64_t>(self_heal_interpreted_insns()); };\n        api.frames = [&]() { return static_cast<uint64_t>(ppu.frame_count()); };\n        const int driver_status = g_rr_driver(api);\n        const bool driver_save_ok = flush_save() != SaveFlush::Failed;\n        write_session_diagnostics(opts, "exit", ppu.frame_count());\n        emit_exit_diagnostics();\n        gbarecomp::overlay_loader_shutdown();\n        runtime_shutdown();\n        return (driver_status == 0 && driver_save_ok) ? 0 : 1;\n    }\n    if (args.tcp_port > 0) {\n        // ── Free-run threading model',
     'runtime.cpp: hand the built machine to the player instead of running a loop'),
    ('src/runtime/asset_picker.cpp',
     '#include "../gba/sha1.h"\n',
     '#include "../gba/sha1.h"\n#include "rr_driver.h"\n#include <cstring>\n',
     'asset_picker.cpp: include the player seam'),
    ('src/runtime/asset_picker.cpp',
     'AssetResult load_and_validate(const std::string& path,\n                              const AssetSpec& spec) {\n    AssetResult r;\n    r.path = path;\n    std::string err;\n    r.bytes = read_file(path, &err);\n',
     'const RrEmbedded& embedded_for(const AssetSpec& spec) {\n    static const RrEmbedded none;\n    if (spec.cache_filename && std::strcmp(spec.cache_filename, "bios.cfg") == 0) return g_rr_embedded_bios;\n    if (spec.cache_filename && std::strcmp(spec.cache_filename, "rom.cfg") == 0) return g_rr_embedded_rom;\n    return none;\n}\n\nAssetResult load_and_validate(const std::string& path,\n                              const AssetSpec& spec) {\n    AssetResult r;\n    r.path = path;\n    std::string err;\n    if (embedded_for(spec).data) {            // the player carries its own copy: same checks, no file\n        const RrEmbedded& image = embedded_for(spec);\n        r.bytes.assign(image.data, image.data + image.size);\n    } else {\n        r.bytes = read_file(path, &err);\n    }\n',
     'asset_picker.cpp: an image linked into the player stands in for the file'),
    ('src/runtime/asset_picker.cpp',
     '    const std::string cache = cache_path(exe_dir, spec.cache_filename);\n',
     '    const std::string cache = cache_path(exe_dir, spec.cache_filename);\n    if (embedded_for(spec).data) return load_and_validate("(embedded)", spec);\n',
     'asset_picker.cpp: take the linked image before any path, cache or picker'),
    ('src/recompile/ram_templates.cpp',
     '                std::vector<uint8_t> bytes(image + offset, image + offset + length);\n                bool patched=false;\n',
     '                std::vector<uint8_t> bytes(image + offset, image + offset + length);\n                bool patched=false;\n                // Words of the source declared as RAM parameters (a [[data_range]] with that note): a routine that keeps its arguments in its own\n                // literal pool has other values there at every call. They are read from the live RAM by the generated loads, so the guard does\n                // not compare them and the template does not hold them.\n                std::vector<uint8_t> data_mask(length,0xFFu);\n                bool data_masked=false;\n                if (data_ranges) for (const auto& range : *data_ranges) {\n                    if (range.note!="RAM parameter word") continue;\n                    for (uint32_t n=0;n<length;++n) {\n                        const uint64_t at=uint64_t(source_pc)+n;\n                        if (at>=range.start && at<range.end) { data_mask[n]=0; bytes[n]=0; data_masked=true; }\n                    }\n                }\n',
     'RAM fragments: bytes declared as RAM parameter words are not part of the template (the guard ignores them)'),
    ('src/recompile/ram_templates.cpp',
     '                        std::vector<uint8_t> masks(length,0xFFu);\n                        bool parameters=false;\n',
     '                        std::vector<uint8_t> masks=data_mask;\n                        bool parameters=data_masked;\n',
     'RAM fragments: bytes declared as RAM parameter words are not part of the template (the guard ignores them) (Arm)'),
    ('src/recompile/ram_templates.cpp',
     '                        if (parameters) t.masks=std::move(masks);\n                    }\n',
     '                        if (parameters) t.masks=std::move(masks);\n                    } else if (data_masked) t.masks=data_mask;\n',
     'RAM fragments: bytes declared as RAM parameter words are not part of the template (the guard ignores them) (Thumb)'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '// Record a bridged miss. Detailed first-occurrence logging is opt-in; the',
     '// The RAM code the converter turns into guarded native code: the 1,024 bytes found at a RAM address, once per version (see the patch of\n// runtime_dispatch_miss that used to hold this block).\nvoid rr_sample_ram_bytes(std::uint32_t entry_pc) {\n    if (const char* miss_bytes_path = std::getenv("GBARECOMP_MISS_BYTES")) {\n        gba::GbaBus* mb = gbarecomp::active_bus();\n        const std::uint32_t base = entry_pc & ~1u;\n        const std::uint8_t* image = nullptr;\n        std::uint32_t window = 0u, size = 0u;\n        if (mb && base >= 0x02000000u && base < 0x02040000u) { image = mb->ewram_ptr(); window = 0x02000000u; size = 256u * 1024u; }\n        else if (mb && base >= 0x03000000u && base < 0x03008000u) { image = mb->iwram_ptr(); window = 0x03000000u; size = 32u * 1024u; }\n        if (image != nullptr) {\n            const std::uint32_t off = base - window;\n            const std::uint32_t len = (size - off) < 1024u ? (size - off) : 1024u;\n            struct SeenAt { std::vector<std::vector<std::uint8_t>> versions; std::vector<std::vector<std::uint32_t>> values; std::vector<char> volatile_word; char cap_reported = 0; };\n            static std::map<std::uint32_t, SeenAt> seen_variants;\n            SeenAt& seen = seen_variants[base];\n            static const std::uint32_t max_variants = std::getenv("GBARECOMP_MISS_VARIANTS") ? std::uint32_t(std::atoi(std::getenv("GBARECOMP_MISS_VARIANTS"))) : 256u;\n            // A word that has taken 8 different values is an argument the caller writes into the routine (not code): it no longer makes a version.\n            const std::uint32_t first = (4u - (base & 3u)) & 3u;\n            const std::uint32_t word_count = len > first ? (len - first) / 4u : 0u;\n            if (seen.values.size() < word_count) { seen.values.resize(word_count); seen.volatile_word.resize(word_count, 0); }\n            bool matches_known = false;\n            for (const std::vector<std::uint8_t>& v : seen.versions) {\n                bool differs = false;\n                for (std::uint32_t i = 0; i < len && i < v.size() && !differs; ++i) {\n                    if (v[i] == image[off + i]) continue;\n                    const bool is_argument = i >= first && (i - first) / 4u < word_count && seen.volatile_word[(i - first) / 4u];\n                    if (!is_argument) differs = true;\n                }\n                if (!differs) { matches_known = true; break; }\n            }\n            bool is_new = !matches_known && seen.versions.size() < max_variants;\n            // A version the cap refuses is told to the converter, once per address, so that the cap is never silent.\n            if (!matches_known && !is_new && !seen.cap_reported) {\n                seen.cap_reported = 1;\n                if (std::FILE* f = std::fopen(miss_bytes_path, "ab")) { std::fprintf(f, "CAPPED %08X %u\\n", base, std::uint32_t(seen.versions.size())); std::fclose(f); }\n            }\n            for (std::uint32_t w = 0; w < word_count; ++w) {\n                const std::uint32_t o = off + first + 4u * w;\n                const std::uint32_t value = std::uint32_t(image[o]) | (std::uint32_t(image[o + 1u]) << 8) | (std::uint32_t(image[o + 2u]) << 16) | (std::uint32_t(image[o + 3u]) << 24);\n                std::vector<std::uint32_t>& values = seen.values[w];\n                if (values.size() < 8u && std::find(values.begin(), values.end(), value) == values.end()) values.push_back(value);\n                if (values.size() >= 8u) seen.volatile_word[w] = 1;\n            }\n            if (is_new) {\n                seen.versions.emplace_back(image + off, image + off + len);\n                if (std::FILE* f = std::fopen(miss_bytes_path, "ab")) {\n                    std::fprintf(f, "%08X ", base);\n                    for (std::uint32_t i = 0; i < len; ++i) std::fprintf(f, "%02x", image[off + i]);\n                    std::fputc(\'\\n\', f);\n                    std::fclose(f);\n                }\n            }\n        }\n    }\n}\n\n// A call target the interpreter bridge executed: it is proposed like a miss, so that the callees of a bridged routine are learned on the pass\n// that bridges it and not one pass per layer. Only cartridge and work RAM addresses with no static entry; a RAM target also gets its bytes sampled.\nvoid rr_bridge_callee(std::uint32_t target, bool thumb) {\n    const bool ram = (target >= 0x02000000u && target < 0x02040000u) || (target >= 0x03000000u && target < 0x03008000u);\n    const bool cart = target >= 0x08000000u && target < 0x0A000000u;\n    if (!ram && !cart) return;\n    static std::map<std::uint32_t, char> seen_cart;\n    if (cart && !seen_cart.emplace(target | (thumb ? 1u : 0u), 1).second) return;\n    if (runtime_has_static_entry(target, thumb ? 1 : 0)) return;\n    if (ram) rr_sample_ram_bytes(target);\n    const std::size_t known = g_misses.size();\n    MissRec& m = g_misses[target];\n    if (g_misses.size() != known) {\n        m.thumb = thumb;\n        // The proposal files are rewritten in full: once for every 32 new targets (and at the end of the run), not for each one.\n        static unsigned unsaved = 0u;\n        if (++unsaved >= 32u) { unsaved = 0u; gbarecomp::self_heal_persist("running"); }\n    }\n}\n\n// Record a bridged miss. Detailed first-occurrence logging is opt-in; the',
     'the probe: the RAM sampler and the bridge-callee recorder are helpers of the miss recorder, and a version the cap refuses is reported'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     "            if (branched && r != armv4t::Interpreter::Result::Swi)\n                hist.note(is_call ? 'C' : 'B', pc, newpc, bridged_insns);\n",
     "            if (branched && r != armv4t::Interpreter::Result::Swi)\n                hist.note(is_call ? 'C' : 'B', pc, newpc, bridged_insns);\n            // A call the bridge executes (a BL, a BLX) and every computed jump that is not a return (BX Rm, MOV PC, LDR PC: a function pointer, a\n            // tail call, a jump table) names a place the game enters from code the engine could not see: it is proposed like a miss.\n            // A transfer that closes a call this bridge opened, lands on the stop address, or is an exception return is a return, not an entry\n            // (`pop {rX}; bx rX`, `mov pc, lr`, `ldr pc, [sp], #4` are not flagged as returns by the decoder).\n            if (branched && r != armv4t::Interpreter::Result::Swi && r != armv4t::Interpreter::Result::ExceptionReturn && !rr_returned &&\n                newpc != stop_pc && (is_call || (insn.is_indirect && !insn.is_return)))\n                rr_bridge_callee(newpc, cpu.thumb);\n",
     'bridge: the call targets the interpreter executes are proposed like misses (the callees of a bridged routine are learned on that pass)'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '            if (branched)\n                while (!call_nest.empty() && newpc == (call_nest.back() & ~1u))\n                    call_nest.pop_back();\n',
     '            bool rr_returned = false;\n            if (branched)\n                while (!call_nest.empty() && newpc == (call_nest.back() & ~1u)) {\n                    rr_returned = true;\n                    call_nest.pop_back();\n                }\n',
     'bridge: the call-nesting update remembers that a transfer closed a call (it is a return: not proposed as an entry)'),
    # A Thumb block transfer with an empty register list (LDMIA/STMIA Rb!,{} PUSH {} POP {}) transfers R15. The vectors (a model, not
    # hardware) store instruction address + 6 whatever the alignment of the instruction; the engine stored ((address + 4) & ~2) + 4,
    # which is address + 8 on a 4-aligned instruction (62 failures of thumb_ldm_stm and thumb_push_pop, all of that kind). The loads that
    # still fail keep bit 0 of the loaded word in R15 in the model, which the model does not do for a non-empty POP {PC}: left as it is.
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '    uint32_t pc = Interpreter::read_reg(cpu, 15, i);\n    if (i.thumb) pc &= ~2u;\n    return pc + 4u;\n',
     '    uint32_t pc = Interpreter::read_reg(cpu, 15, i);\n    return i.thumb ? pc + 2u : pc + 4u;\n',
     'Thumb empty-list STMIA/PUSH stores the instruction address + 6 at any alignment (interpreter)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/arm_codegen.cpp',
     '    if (ctx.runtime_pc_base.empty()) return fmt_hex32(((ins.pc + 4u) & ~2u) + 4u);\n    return "((" + pc_expr(ins.pc + 4u, ctx) + " & ~2u) + 4u)";\n',
     '    return pc_expr(ins.pc + 6u, ctx);\n',
     'Thumb empty-list STMIA/PUSH stores the instruction address + 6 at any alignment (generated code)'),
    # The sound of a bounded run: a hash of every sample the mixer produced (the 16-bit signed value, in order), kept in the one place where a sample is pushed, and printed
    # by the snapshot line of the probe next to the memory and CPU hashes, so that the native run and the interpreter's run are compared on the sound too.
    ('src/gba/gba_audio.h',
     '    uint64_t samples_generated() const { return samples_generated_; }\n',
     '    uint64_t samples_generated() const { return samples_generated_; }\n    // A hash of every sample the mixer produced, in order (the probe snapshot compares the native run with the interpreter on it).\n    uint64_t audio_hash() const { return audio_hash_; }\n',
     'the probe: a hash of every mixed sample (accessor)'),
    ('src/gba/gba_audio.h',
     '    uint64_t    samples_generated_ = 0;\n',
     '    uint64_t    samples_generated_ = 0;\n    uint64_t    audio_hash_ = 1469598103934665603ull;\n',
     'the probe: a hash of every mixed sample (member)'),
    ('src/gba/gba_audio.cpp',
     '    ++samples_generated_;\n}\n\nvoid GbaAudio::cap_push(',
     '    ++samples_generated_;\n    audio_hash_ = (audio_hash_ ^ static_cast<uint16_t>(s)) * 1099511628211ull;\n}\n\nvoid GbaAudio::cap_push(',
     'the probe: a hash of every mixed sample (update in ring_push)'),
    # The link cable of a match for every cartridge (docs/GAME_BOY_ADVANCE.md, "The link cable on every game"). Inside a session an address with no generated function stopped
    # the match ("multiplayer native dispatch entry is missing"): the consoles take turns, so a whole interpreted function cannot be bridged as a single player's run does. The
    # same session already runs one instruction at a time through the shell of a callback (`runtime_session_ram_dispatch_boundary`): the missing address now takes that way, the
    # reference interpreter executes ONE instruction (`runtime_force_interp_step`, the cycles charged to the console as any instruction's), and the next dispatch looks for a
    # generated entry again. Off unless the host sets `g_runtime_session_interp_fallback` (our player does for a cable match); counted (`g_runtime_session_fallback_entries`,
    # `g_runtime_session_fallback_distinct`, and the interpreter's own instruction count) and every distinct address is written to the log once.
    ('src/armv4t/runtime_arm.h',
     'extern int g_runtime_force_interp_step_active;\n',
     'extern int g_runtime_force_interp_step_active;\n// A match (session) reached an address with no generated function: a host that allows the fallback is asked to run it (true: handled, one instruction of the interpreter).\nextern bool (*g_runtime_session_miss_hook)(uint32_t pc, int thumb);\nextern int g_runtime_session_interp_fallback;\nextern unsigned long long g_runtime_session_fallback_entries, g_runtime_session_fallback_distinct;\n',
     'session fallback: the declarations'),
    ('src/armv4t/runtime_arm.cpp',
     'extern "C" int g_runtime_force_interp_step_active = 0;\n',
     'extern "C" int g_runtime_force_interp_step_active = 0;\nextern "C" bool (*g_runtime_session_miss_hook)(uint32_t pc, int thumb) = nullptr;\nextern "C" int g_runtime_session_interp_fallback = 0;\nextern "C" unsigned long long g_runtime_session_fallback_entries = 0, g_runtime_session_fallback_distinct = 0;\n',
     'session fallback: the definitions'),
    ('src/armv4t/runtime_arm.cpp',
     '    if (g_resumable_context) {\n        char message[96];\n        std::snprintf(message,sizeof(message),"multiplayer native dispatch entry is missing: %08x (%s)",',
     '    if (g_resumable_context) {\n        if (g_runtime_session_miss_hook && g_runtime_session_miss_hook(pc, thumb ? 1 : 0)) return nullptr;\n        char message[96];\n        std::snprintf(message,sizeof(message),"multiplayer native dispatch entry is missing: %08x (%s)",',
     'session fallback: a missing entry asks the host before it stops the match'),
    ('src/runtime/runtime_bus_bridge.cpp',
     'void runtime_session_execution(bool enabled) {\n    g_runtime_native_region_context=enabled?0u:1u;\n',
     '// A session reached an address with no generated function (see g_runtime_session_interp_fallback). Called from a generated body (`g_session_instruction_started`): the address\n// is resumed from the session\'s own loop, after every machine paid the caller\'s cycle debt, as a callback is. Called from that loop: one instruction of the reference interpreter.\nstatic bool session_interp_miss(uint32_t pc, int thumb) {\n    if (!g_session_execution || !g_runtime_session_interp_fallback) return false;\n    if (g_session_instruction_started) {\n        static uint32_t seen[64];\n        const uint32_t key = (pc & ~1u) | (thumb ? 1u : 0u);\n        ++g_runtime_session_fallback_entries;\n        bool known = false;\n        for (unsigned long long i = 0; i < g_runtime_session_fallback_distinct && i < 64; ++i) known = known || seen[i] == key;\n        if (!known) {\n            if (g_runtime_session_fallback_distinct < 64) seen[g_runtime_session_fallback_distinct] = key;\n            if (++g_runtime_session_fallback_distinct <= 32)\n                std::fprintf(stderr, "[session] no generated function at %08x (%s): the interpreter runs it, counted\\n", pc, thumb ? "Thumb" : "ARM");\n        }\n        g_cpu.R[15] = pc;\n        throw RuntimeDispatchYield{};\n    }\n    g_session_slice = false;\n    runtime_force_interp_step();\n    return true;\n}\nvoid runtime_session_execution(bool enabled) {\n    g_runtime_session_miss_hook = enabled ? session_interp_miss : nullptr;\n    g_runtime_native_region_context=enabled?0u:1u;\n',
     'session fallback: the interpreter runs an address with no generated function, one instruction at a time, counted'),
    # Three fixes carried from upstream mstan/gbarecomp without a pin bump (read at its head 23f6350, 27 November 2026; docs/UPSTREAMS.md). Checked by
    # tools/gba_upstream_fixes_selftest.py, which fails on the pinned engine without them.
    # b8602ad22: the SDK string "SRAM_F_V" names an SRAM (FRAM) cartridge; without it the engine gave such a cartridge no save chip.
    ('src/gba/gba_rom_header.cpp',
     '    { "SRAM_V",     SaveType::SRAM     },\n',
     '    { "SRAM_F_V",   SaveType::SRAM     },\n    { "SRAM_V",     SaveType::SRAM     },\n',
     'upstream b8602ad22: the SRAM_F_V save signature'),
    # c0f3e81ac: a semi-transparent sprite is alpha-blended even where a window turns the colour effects off (the window still hides the layer).
    ('src/gba/gba_ppu.cpp',
     '            bool t1 = blend_enabled(ux) &&\n                obj_mode == 1;\n            submit(ux, color, key, 4, t1, obj_target2);\n',
     '            // A semi-transparent OBJ forces alpha whatever the window says of colour effects (its layer visibility was checked above).\n            const bool t1 = obj_mode == 1;\n            submit(ux, color, key, 4, t1, obj_target2);\n',
     'upstream c0f3e81ac: semi-transparent OBJ alpha inside windows'),
    ('src/gba/gba_ppu.cpp',
     '                bool t1 = (blend_enabled(ux) || authored_margin) && obj_mode == 1;\n',
     '                const bool t1 = obj_mode == 1;\n',
     'upstream c0f3e81ac: the same in the wide renderer'),
    ('src/gba/gba_ppu.cpp',
     '                       pixel.semi_transparent && blend_enabled(x),\n',
     '                       pixel.semi_transparent,\n',
     'upstream c0f3e81ac: the same for the wide renderer\'s deferred sprite pixels'),
    # HALT wakes when IE and IF overlap even with the interrupt not taken (IME clear or CPSR.I set); the pin only woke a HALT through the vectored entry.
    ('src/gba/gba_io.h',
     '    void clear_halt() { halted_ = false; }\n',
     '    void clear_halt() { halted_ = false; }\n    // HALT wakes when IE and IF overlap, even when IRQ entry is masked (upstream mstan/gbarecomp).\n    bool halt_wake_pending() const {\n        return halted_ && (io_[IoReg::HALTCNT] & 0x80u) == 0 && (ie() & if_reg()) != 0;\n    }\n',
     'upstream HALT wake: the predicate'),
    ('src/runtime/runtime_bus_bridge.cpp',
     '        runtime_irq(g_cpu.R[15]);\n    }\n\n#ifdef GBA_COSIM',
     '        runtime_irq(g_cpu.R[15]);\n    } else if (bus->io().halt_wake_pending()) {\n        bus->io().clear_halt();\n    }\n\n#ifdef GBA_COSIM',
     'upstream HALT wake: a masked interrupt ends the HALT'),
    # The interpreter bridge of a solo game (every interpreted instruction outside a generated function) made its data accesses on the raw bus; generated code
    # and the reference interpreter go through the runtime, which catches the devices up on an I/O access. Found on an unused walk of Alien Hominid (a bridged
    # DMA3 start charged 20 cycles less, then the memory and the sound differed from the interpreter).
    ('src/runtime/runtime_arm_default_aborts.cpp',
     'extern "C" uint32_t g_bridge_max_call_depth = 0;\n',
     '// Retro-Recomp: the data adapter of the force-interpreter, declared here so that the self-heal bridge uses it too. The bridge ran its instructions on the raw bus,\n// which skips the device catch-up of an I/O access (a DMA started by a bridged store stole its cycles at another instruction than in generated code or the\n// interpreter): the game saw other memory and heard other sound than on the console model.\nextern "C" uint8_t  bus_read_u8 (uint32_t);\nextern "C" uint16_t bus_read_u16(uint32_t);\nextern "C" uint32_t bus_read_u32(uint32_t);\nextern "C" void     bus_write_u8 (uint32_t, uint8_t);\nextern "C" void     bus_write_u16(uint32_t, uint16_t);\nextern "C" void     bus_write_u32(uint32_t, uint32_t);\n\nnamespace {\n// armv4t::Bus adapter whose data accesses forward to the runtime bridge (identical\n// to the recomp path). access_cycles forwards to the real bus (the bridge\'s\n// runtime_mem_cycles does the same), so cycle COST is unchanged — only the\n// device-materialization timing is now matched. NOT used for the instruction FETCH\n// (code fetches don\'t route through the bridge in the recomp either).\nstruct ForceInterpBus : armv4t::Bus {\n    gba::GbaBus* raw;\n    explicit ForceInterpBus(gba::GbaBus* b) : raw(b) {}\n    uint8_t  read8 (uint32_t a) override { return bus_read_u8(a); }\n    uint16_t read16(uint32_t a) override { return bus_read_u16(a); }\n    uint32_t read32(uint32_t a) override { return bus_read_u32(a); }\n    void write8 (uint32_t a, uint8_t  v) override { bus_write_u8(a, v); }\n    void write16(uint32_t a, uint16_t v) override { bus_write_u16(a, v); }\n    void write32(uint32_t a, uint32_t v) override { bus_write_u32(a, v); }\n    uint32_t access_cycles(uint32_t a, uint8_t w, bool s) const override {\n        return raw->access_cycles(a, w, s);\n    }\n    // Fetch waits and the prefetch buffer are bus timing state, not data\n    // accesses: forward to the real bus exactly like access_cycles.\n    uint32_t code_wait(uint32_t pc, bool t, bool s) const override {\n        return raw->code_wait(pc, t, s);\n    }\n    int32_t prefetch_stall(int32_t w, uint32_t pc, bool t) override {\n        return raw->prefetch_stall(w, pc, t);\n    }\n};\n}  // namespace\n\nextern "C" uint32_t g_bridge_max_call_depth = 0;\n',
     'bridge data accesses: the adapter declared before the bridge'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     'extern "C" uint8_t  bus_read_u8 (uint32_t);\nextern "C" uint16_t bus_read_u16(uint32_t);\nextern "C" uint32_t bus_read_u32(uint32_t);\nextern "C" void     bus_write_u8 (uint32_t, uint8_t);\nextern "C" void     bus_write_u16(uint32_t, uint16_t);\nextern "C" void     bus_write_u32(uint32_t, uint32_t);\n\nnamespace {\n// armv4t::Bus adapter whose data accesses forward to the runtime bridge (identical\n// to the recomp path). access_cycles forwards to the real bus (the bridge\'s\n// runtime_mem_cycles does the same), so cycle COST is unchanged — only the\n// device-materialization timing is now matched. NOT used for the instruction FETCH\n// (code fetches don\'t route through the bridge in the recomp either).\nstruct ForceInterpBus : armv4t::Bus {\n    gba::GbaBus* raw;\n    explicit ForceInterpBus(gba::GbaBus* b) : raw(b) {}\n    uint8_t  read8 (uint32_t a) override { return bus_read_u8(a); }\n    uint16_t read16(uint32_t a) override { return bus_read_u16(a); }\n    uint32_t read32(uint32_t a) override { return bus_read_u32(a); }\n    void write8 (uint32_t a, uint8_t  v) override { bus_write_u8(a, v); }\n    void write16(uint32_t a, uint16_t v) override { bus_write_u16(a, v); }\n    void write32(uint32_t a, uint32_t v) override { bus_write_u32(a, v); }\n    uint32_t access_cycles(uint32_t a, uint8_t w, bool s) const override {\n        return raw->access_cycles(a, w, s);\n    }\n    // Fetch waits and the prefetch buffer are bus timing state, not data\n    // accesses: forward to the real bus exactly like access_cycles.\n    uint32_t code_wait(uint32_t pc, bool t, bool s) const override {\n        return raw->code_wait(pc, t, s);\n    }\n    int32_t prefetch_stall(int32_t w, uint32_t pc, bool t) override {\n        return raw->prefetch_stall(w, pc, t);\n    }\n};\n}  // namespace\n\nextern "C" void runtime_force_interp_step(void) {',
     'extern "C" void runtime_force_interp_step(void) {',
     'bridge data accesses: the adapter moved'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '        armv4t::Interpreter::Result r =\n            armv4t::Interpreter::step(cpu, *bus, insn, &cyc);\n        ++bridged_insns;\n',
     '        ForceInterpBus data(bus);          // data accesses as the generated code and the interpreter make them (the fetch above stays on the raw bus)\n        armv4t::Interpreter::Result r =\n            armv4t::Interpreter::step(cpu, data, insn, &cyc);\n        ++bridged_insns;\n',
     'bridge data accesses go through the runtime bridge like generated code'),
    # Interrupts at the return of an exception. The generated return (`subs pc, lr, #4` of the BIOS IRQ handler, `movs pc, lr` of its SWI
    # epilogue) charges its cycles while IRQs are masked and then restores the CPSR: an interrupt already pending (a second source raised in
    # the handler) was taken one instruction of the interrupted code later than on the ARM7TDMI and in the engine's interpreter, which take it
    # before that instruction. The native run then stayed a cycle off the interpreter and the conversion's final check failed on games with
    # several interrupt sources (five player reports of 30 Nov 2026). The pending interrupt is now taken right after the restore. After an IRQ
    # handler, in a loop of `runtime_irq` (the interpreter's IRQ return defers to that loop too), never a nested call, so a source that stays
    # raised does not grow the host stack; after a BIOS call, by one call that this loop bounds.
    ('src/armv4t/runtime_arm.cpp',
     'extern "C" void runtime_exception_return(uint32_t new_pc) {\n',
     '// Retro-Recomp: an interrupt pending and unmasked now (runtime_bus_bridge.cpp: the check of runtime_tick, outside a session).\n'
     'extern "C" int runtime_irq_pending_now(void);\n\n'
     'extern "C" void runtime_exception_return(uint32_t new_pc) {\n',
     'IRQ at return: declare the pending-interrupt check'),
    ('src/armv4t/runtime_arm.cpp',
     '            gbarecomp::runtime_suspend_dispatch();\n            return;\n        }\n    }\n}\n\n'
     'extern "C" void runtime_note_interpreted_exception_return',
     '            gbarecomp::runtime_suspend_dispatch();\n            return;\n        }\n    }\n'
     '    // The return of a BIOS call restores the caller\'s CPSR: an interrupt already pending is taken before the caller\'s next instruction,\n'
     '    // as the ARM7TDMI and the interpreter do (the generated return ticked its cycles while IRQs were still masked). The return of an IRQ\n'
     '    // handler is left to the loop of runtime_irq, which takes it there without nesting.\n'
     '    if (old_mode == 0x13u && !g_resumable_context && runtime_irq_pending_now()) runtime_irq(g_cpu.R[15]);\n'
     '}\n\n'
     'extern "C" void runtime_note_interpreted_exception_return',
     'IRQ at return: a BIOS call takes a pending interrupt before the next instruction'),
    ('src/armv4t/runtime_arm.cpp',
     'extern "C" void runtime_irq(uint32_t return_address) {\n    ++g_runtime_irq_entries;',
     '// Retro-Recomp: one exception entry and its handler driven to the return (the engine\'s runtime_irq); runtime_irq below loops on it.\n'
     'static void runtime_irq_once(uint32_t return_address) {\n    ++g_runtime_irq_entries;',
     'IRQ at return: one interrupt, its handler driven to its return'),
    ('src/armv4t/runtime_arm.cpp',
     '        clamp_call_return_hostless();\n    }\n    --g_irq_nest_depth;\n}\n',
     '        clamp_call_return_hostless();\n    }\n    --g_irq_nest_depth;\n}\n\n'
     '// An interrupt still pending, and unmasked by the CPSR the handler\'s return restored, is taken before the interrupted code\'s next\n'
     '// instruction (ARM7TDMI). Taken here, in a loop at the same host depth: a source that stays raised runs its handler again and again\n'
     '// without growing the host stack, as the console\'s own stack does not grow. A resumable session leaves its continuation to the GBA.\n'
     'extern "C" void runtime_irq(uint32_t return_address) {\n'
     '    runtime_irq_once(return_address);\n'
     '    while (!g_resumable_context && runtime_irq_pending_now()) runtime_irq_once(g_cpu.R[15]);\n'
     '}\n',
     'IRQ at return: the loop that takes a pending interrupt after the handler returns'),
    ('src/runtime/runtime_bus_bridge.cpp',
     'extern "C" void runtime_tick(uint32_t cycles) {\n',
     '// Retro-Recomp: set by the force-interpreter for the tick of an IRQ handler\'s return, whose pending interrupt the loop of runtime_irq\n'
     '// takes right after (at the same cycle, no instruction between): the tick does not nest it.\n'
     'extern "C" int g_irq_return_defer = 0;\n\n'
     '// Retro-Recomp: the interrupt check of runtime_tick, for the loop of runtime_irq and the return of a BIOS call (runtime_arm.cpp).\n'
     'extern "C" int runtime_irq_pending_now(void) {\n'
     '    if (g_session_execution || g_runtime_shadow_tick) return 0;\n'
     '    auto* bus = gbarecomp::g_active_bus;\n'
     '    if (!bus || !gbarecomp::g_active_ppu || bus->io().halted()) return 0;\n'
     '    if (!bus->io().irq_pending() || (g_cpu.cpsr & CPSR_I_BIT) != 0) return 0;\n'
     '    g_runtime_irq_from_halt = 0u;\n'
     '    return 1;\n'
     '}\n\n'
     'extern "C" void runtime_tick(uint32_t cycles) {\n',
     'IRQ at return: the pending-interrupt check'),
    ('src/runtime/runtime_bus_bridge.cpp',
     '    if (bus->io().irq_pending() && (g_cpu.cpsr & CPSR_I_BIT) == 0) {\n',
     '    if (!g_irq_return_defer && bus->io().irq_pending() && (g_cpu.cpsr & CPSR_I_BIT) == 0) {\n',
     'IRQ at return: the tick of an interpreted IRQ return leaves the interrupt to the loop'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     'extern "C" uint32_t g_irq_nest_depth;\n',
     'extern "C" uint32_t g_irq_nest_depth;\nextern "C" int g_irq_return_defer;          // Retro-Recomp: runtime_bus_bridge.cpp\n',
     'IRQ at return: declare the deferral of the interpreter'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '            runtime_note_interpreted_exception_return(old_mode);\n        }\n        g_tick_ctx = "finterp"; runtime_tick(cyc); g_tick_ctx = "gen";\n',
     '            runtime_note_interpreted_exception_return(old_mode);\n'
     '            if (old_mode == 0x12u && g_irq_nest_depth) g_irq_return_defer = 1;   // Retro-Recomp: the loop of runtime_irq takes it, not a nested tick\n'
     '        }\n        g_tick_ctx = "finterp"; runtime_tick(cyc); g_tick_ctx = "gen";\n        g_irq_return_defer = 0;\n',
     'IRQ at return: the interpreter\'s IRQ return defers to the loop'),
    # The strict check asked the environment at every interpreted instruction (a Windows getenv scans it each time), which was nearly all the
    # host time of the sampled interpreter replay. It is read once; nothing changes it during a run. Upstream made it a build switch on 2 December 2026 (bb559d9).
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '    const char* value=std::getenv("GBARECOMP_STRICT_STATIC");\n    if (!value || !value[0] || value[0]==\'0\') return;\n',
     '    static const bool strict=[] {          // Retro-Recomp: read once, not at every interpreted instruction\n'
     '        const char* value=std::getenv("GBARECOMP_STRICT_STATIC");\n        return value && value[0] && value[0]!=\'0\';\n    }();\n'
     '    if (!strict) return;\n',
     'strict interpreter check: the environment is read once'),
    # The ARM7TDMI ignores the two low bits of the address of an ARM opcode, so a transfer that stays in or enters ARM state with bit 1 set runs the word below.
    # The engine cleared bit 0 only: `bx pc` at an address with bit 1 set (Donkey Kong Country, Golden Sun - The Lost Age, Mario Golf: players' reports of
    # 19 December 2026) went on two bytes too far, on shifted words, until one was undefined. Proof without a ROM: tools/gba_dispatch_selftest.py.
    ('external/arm-recomp-core/profiles/armv4t_gba/arm_codegen.cpp',
     '            body << indent << "uint32_t " << target_var << " = "\n'
     '                 << read_reg_expr(ins.rm, ins, ctx) << ";\\n";\n'
     '            body << indent << "g_cpu.R[15] = " << target_var << " & ~1u;\\n";\n',
     '            body << indent << "uint32_t " << target_var << " = "\n'
     '                 << read_reg_expr(ins.rm, ins, ctx) << ";\\n";\n'
     '            // Retro-Recomp: ARM opcodes are fetched at word addresses, bit 1 of an ARM target is ignored (`bx pc` at an address with bit 1 set).\n'
     '            body << indent << "if (!(" << target_var << " & 1u)) " << target_var << " &= ~3u;\\n";\n'
     '            body << indent << "g_cpu.R[15] = " << target_var << " & ~1u;\\n";\n',
     'ARM fetch alignment: BX (generated code)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/arm_codegen.cpp',
     '            body << indent << "g_cpu.R[15] = " << val_var << " & ~1u;\\n";\n'
     '            body << dynamic_refill_stmt(ins, val_var + " & ~1u",\n',
     '            if (!ins.thumb) body << indent << val_var << " &= ~3u;\\n";   // Retro-Recomp: a word address (LDR PC keeps the ARM state)\n'
     '            body << indent << "g_cpu.R[15] = " << val_var << " & ~1u;\\n";\n'
     '            body << dynamic_refill_stmt(ins, val_var + " & ~1u",\n',
     'ARM fetch alignment: LDR PC (generated code)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/arm_codegen.cpp',
     '            body << indent << "g_cpu.R[15] = " << pcv << " & ~1u;\\n";\n'
     '            body << dynamic_refill_stmt(ins, "g_cpu.R[15]",\n',
     '            body << indent << "g_cpu.R[15] = " << pcv << (ins.thumb ? " & ~1u;\\n" : " & ~3u;\\n");   // Retro-Recomp: a word address in ARM state\n'
     '            body << dynamic_refill_stmt(ins, "g_cpu.R[15]",\n',
     'ARM fetch alignment: LDM of R15 alone (generated code)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/arm_codegen.cpp',
     '                } else {\n'
     '                    body << indent << "g_cpu.R[15] = " << pcv << " & ~1u;\\n";\n'
     '                }\n',
     '                } else {\n'
     '                    body << indent << "g_cpu.R[15] = " << pcv << (ins.thumb ? " & ~1u;\\n" : " & ~3u;\\n");   // Retro-Recomp: a word address in ARM state\n'
     '                }\n',
     'ARM fetch alignment: LDM with R15 (generated code)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '            cpu.R[15] = target & ~1u;\n',
     '            cpu.R[15] = target & (cpu.thumb ? ~1u : ~3u);   // Retro-Recomp: ARM opcodes are fetched at word addresses\n',
     'ARM fetch alignment: BX (interpreter)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '                        cpu.R[15] = v & ~1u;\n'
     '                    }\n'
     '                    wrote_pc = true;\n'
     '                } else {\n',
     '                        cpu.R[15] = v & (i.thumb ? ~1u : ~3u);   // Retro-Recomp: a word address in ARM state\n'
     '                    }\n'
     '                    wrote_pc = true;\n'
     '                } else {\n',
     'ARM fetch alignment: LDM of R15 alone (interpreter)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '                            cpu.R[15] = v & ~1u;\n',
     '                            cpu.R[15] = v & (i.thumb ? ~1u : ~3u);   // Retro-Recomp: a word address in ARM state\n',
     'ARM fetch alignment: LDM with R15 (interpreter)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '    swap_r8_12_banks(cpu, old_mode, new_mode);\n'
     '\n'
     '    cpu.R[15] = new_pc;\n'
     '}\n',
     '    swap_r8_12_banks(cpu, old_mode, new_mode);\n'
     '\n'
     '    cpu.R[15] = new_pc & (cpu.thumb ? ~1u : ~3u);   // Retro-Recomp: aligned for the state the SPSR restores\n'
     '}\n',
     'ARM fetch alignment: exception return (interpreter)'),
    ('src/armv4t/runtime_arm.cpp',
     '        if (swi_ledger_validate(new_pc, &ledger_pc)) {\n'
     '            new_pc = ledger_pc;\n'
     '        }\n'
     '    }\n'
     '    g_cpu.R[15] = new_pc;\n',
     '        if (swi_ledger_validate(new_pc, &ledger_pc)) {\n'
     '            new_pc = ledger_pc;\n'
     '        }\n'
     '    }\n'
     '    g_cpu.R[15] = new_pc & ((spsr & CPSR_T_BIT) ? ~1u : ~3u);   // Retro-Recomp: aligned for the state the SPSR restores\n',
     'ARM fetch alignment: exception return (runtime)'),
    ('src/recompile/function_finder.cpp',
     '        uint32_t target = raw & ~uint32_t{1};\n'
     '        const uint32_t target_step =\n'
     '            (target_mode == CpuMode::Thumb) ? 2u : 4u;\n',
     '        // Retro-Recomp: an ARM target is a word address, whatever its bit 1.\n'
     '        uint32_t target = raw & (target_mode == CpuMode::Thumb ? ~uint32_t{1} : ~uint32_t{3});\n'
     '        const uint32_t target_step =\n'
     '            (target_mode == CpuMode::Thumb) ? 2u : 4u;\n',
     'ARM fetch alignment: a resolved target (finder)'),
    # The generated code's call-return stack (1,024 entries, one host frame each) is not an error when it is full: a Thumb `bl` used as a long branch in a
    # loop whose head the engine cannot prove free of LR (a jump table: Banjo-Kazooie - Grunty's Revenge) leaves one entry a turn until the next VBlank.
    # Proof without a ROM: tools/gba_dispatch_selftest.py.
    ('src/armv4t/runtime_arm.cpp',
     '    if (g_call_return_depth >= kCallReturnStackSize) {\n'
     '        std::fprintf(stderr,\n'
     '                     "runtime_arm: generated call-return stack overflow "\n'
     '                     "at return_pc=0x%08X\\n",\n'
     '                     pc);\n'
     '        runtime_trace_dump_recent(96);\n'
     '        std::abort();\n'
     '    }\n',
     '    if (g_call_return_depth >= kCallReturnStackSize) {\n'
     '        // Retro-Recomp: not an error. A guest may leave calls it never returns through (a Thumb `bl` used as a long branch in a loop); every\n'
     "        // entry is a hint, a return that finds none dispatches. The callee's first instruction yields and the host frames unwind; the\n"
     "        // guest's state and clock do not change. A match runs in short slices whose entries become evictable: the hint is only skipped.\n"
     '        static unsigned long long unwinds = 0;\n'
     '        if ((++unwinds & (unwinds - 1u)) == 0)\n'
     '            std::fprintf(stderr, "runtime_arm: call-return stack full at return_pc=0x%08X, host frames unwound (#%llu)\\n", pc, unwinds);\n'
     '        if (!g_resumable_context) g_call_return_unwind = 1;\n'
     '        return;\n'
     '    }\n',
     'Call-return stack full: unwind instead of aborting'),
    ('src/armv4t/runtime_arm.cpp',
     'extern "C" int runtime_call_should_return(uint32_t target_pc) {\n',
     '// Retro-Recomp: set when a call found the stack full. runtime_should_yield() then unwinds the generated code as it does at a VBlank, and the loop\n'
     '// that dispatches next (the runner, or runtime_irq for a handler) drops the entries: no host frame waits on them any more.\n'
     'extern "C" int g_call_return_unwind = 0;\n'
     '\n'
     '// Called by a loop that is about to dispatch: the host frames above it are gone, so are the entries above the active IRQ floor.\n'
     'extern "C" void runtime_call_return_unwound(void) {\n'
     '    if (!g_call_return_unwind) return;\n'
     '    g_call_return_unwind = 0;\n'
     '    g_call_return_depth = g_call_return_floor;\n'
     '    clamp_call_return_hostless();\n'
     '}\n'
     '\n'
     'extern "C" int runtime_call_should_return(uint32_t target_pc) {\n',
     'Call-return stack full: the end of the unwinding'),
    ('src/armv4t/runtime_arm.cpp',
     '    auto drive_irq_instruction = []() {\n',
     "    const int saved_unwind = g_call_return_unwind;          // Retro-Recomp: the interrupted code's own request waits for its handler\n"
     '    g_call_return_unwind = 0;\n'
     '    auto drive_irq_instruction = []() {\n'
     '        runtime_call_return_unwound();\n',
     'Call-return stack full: an interrupt handler unwinds to its own loop'),
    ('src/armv4t/runtime_arm.cpp',
     '    --g_irq_nest_depth;\n'
     '}\n'
     '\n',
     '    g_call_return_unwind = saved_unwind;\n'
     '    --g_irq_nest_depth;\n'
     '}\n'
     '\n',
     "Call-return stack full: the interrupted code's request comes back"),
    ('src/armv4t/runtime_arm.cpp',
     '    g_swi_ledger_depth = 0;\n'
     '    gbarecomp::runtime_arm::g_bus_handle = bus_handle;\n',
     '    g_swi_ledger_depth = 0;\n'
     '    g_call_return_unwind = 0;\n'
     '    gbarecomp::runtime_arm::g_bus_handle = bus_handle;\n',
     'Call-return stack full: no request at a start'),
    ('src/armv4t/runtime_arm.h',
     'bool runtime_should_yield(void);\n',
     'bool runtime_should_yield(void);\n'
     'extern int g_call_return_unwind;               // Retro-Recomp: the generated code unwinds to the loop that dispatches (read before every instruction)\n'
     'void runtime_call_return_unwound(void);\n',
     'Call-return stack full: declarations'),
    ('src/runtime/runtime_bus_bridge.cpp',
     '    auto* bus = gbarecomp::g_active_bus;\n'
     '\n'
     '    // ── BIOS open-bus prefetch latch (MC-HP-002) ─────────────────────────\n',
     '    if (g_call_return_unwind) return true;          // Retro-Recomp: before the latch, whose PC may be of code left behind\n'
     '    auto* bus = gbarecomp::g_active_bus;\n'
     '\n'
     '    // ── BIOS open-bus prefetch latch (MC-HP-002) ─────────────────────────\n',
     'Call-return stack full: the yield, before the BIOS latch'),
    ('src/runtime/runtime.cpp',
     '             g_runtime_force_interp_hook(step_pc, step_thumb))) {\n'
     '            runtime_force_interp_step();\n',
     '             g_runtime_force_interp_hook(step_pc, step_thumb))) {\n'
     '            runtime_call_return_unwound();\n'
     '            runtime_force_interp_step();\n',
     'Call-return stack full: the runner (interpreter)'),
    ('src/runtime/runtime.cpp',
     '        } else {\n'
     '            runtime_dispatch(g_cpu.R[15]);\n'
     '        }\n'
     '        ++taken;\n',
     '        } else {\n'
     '            runtime_call_return_unwound();\n'
     '            runtime_dispatch(g_cpu.R[15]);\n'
     '        }\n'
     '        ++taken;\n',
     'Call-return stack full: the runner (generated code)'),
    # A thread switch in an interrupt handler (tools/gba_dispatch_selftest.py). The handler of a game with threads saves the interrupted thread, writes
    # another one's registers where the BIOS takes them back and returns to that one. The engine put R0-R3 and R12 of the interrupted thread back
    # after the BIOS had restored the new thread's, and the generated code that was interrupted went on with its next instruction whatever address
    # the handler had returned to: old code on the new thread's stack, until a jump to nowhere stopped the game (The Ant Bully, 27 Dec 2026). The
    # registers are now what the BIOS code restores. When the return address or state is not the interrupted one, the CPU is kept as the handler left it,
    # the host frames unwind as for a full call-return stack (above), and the loop that dispatches next puts that CPU back.
    ('src/armv4t/runtime_arm.cpp',
     'uint32_t g_call_return_hostless = 0;\n',
     'uint32_t g_call_return_hostless = 0;\n'
     '// Retro-Recomp: an interrupt handler returned to other code than the interrupted one (a thread switch). The CPU as it left it: the interrupted\n'
     '// generated instruction still writes its own PC and state while its host frames unwind.\n'
     'bool g_thread_switch = false;\n'
     'ArmCpuState g_thread_switch_cpu = {};\n',
     'Thread switch in an interrupt: the CPU of the new thread'),
    ('src/armv4t/runtime_arm.cpp',
     '    g_call_return_unwind = 0;\n'
     '    g_call_return_depth = g_call_return_floor;\n',
     '    g_call_return_unwind = 0;\n'
     '    if (g_thread_switch) { g_cpu = g_thread_switch_cpu; g_thread_switch = false; }\n'
     '    g_call_return_depth = g_call_return_floor;\n',
     'Thread switch in an interrupt: the new thread runs'),
    ('src/armv4t/runtime_arm.cpp',
     '    g_cpu.R[0]  = saved_r0;\n'
     '    g_cpu.R[1]  = saved_r1;\n'
     '    g_cpu.R[2]  = saved_r2;\n'
     '    g_cpu.R[3]  = saved_r3;\n'
     '    g_cpu.R[12] = saved_r12;\n',
     '    if (g_bios_hle_hook) {          // Retro-Recomp: the BIOS code restores them itself, and a handler may have changed what it restores\n'
     '        g_cpu.R[0]  = saved_r0;\n'
     '        g_cpu.R[1]  = saved_r1;\n'
     '        g_cpu.R[2]  = saved_r2;\n'
     '        g_cpu.R[3]  = saved_r3;\n'
     '        g_cpu.R[12] = saved_r12;\n'
     '    }\n',
     'Thread switch in an interrupt: the registers the BIOS restored stay'),
    ('src/armv4t/runtime_arm.cpp',
     '            for (unsigned i = 0; i < 4; ++i) g_cpu.R[i] = frame.preserved[i];\n'
     '            g_cpu.R[12] = frame.preserved[4];\n',
     '            if (g_bios_hle_hook) {          // Retro-Recomp: as in runtime_irq_once\n'
     '                for (unsigned i = 0; i < 4; ++i) g_cpu.R[i] = frame.preserved[i];\n'
     '                g_cpu.R[12] = frame.preserved[4];\n'
     '            }\n',
     'Thread switch in an interrupt: the registers the BIOS restored stay (a match)'),
    ('src/armv4t/runtime_arm.cpp',
     'extern "C" void runtime_irq(uint32_t return_address) {\n'
     '    runtime_irq_once(return_address);\n'
     '    while (!g_resumable_context && runtime_irq_pending_now()) runtime_irq_once(g_cpu.R[15]);\n',
     'extern "C" void runtime_irq(uint32_t return_address) {\n'
     '    const uint32_t state = g_cpu.cpsr & CPSR_T_BIT;\n'
     '    runtime_irq_once(return_address);\n'
     '    while (!g_resumable_context && runtime_irq_pending_now()) runtime_irq_once(g_cpu.R[15]);\n'
     '    if (!g_resumable_context && (g_cpu.R[15] != return_address || (g_cpu.cpsr & CPSR_T_BIT) != state)) {\n'
     '        g_thread_switch_cpu = g_cpu;\n'
     '        g_thread_switch = true;\n'
     '        g_call_return_unwind = 1;\n'
     '    }\n',
     'Thread switch in an interrupt: a return to other code unwinds the interrupted one'),
    ('src/armv4t/runtime_arm.cpp',
     '    g_call_return_unwind = 0;\n'
     '    gbarecomp::runtime_arm::g_bus_handle = bus_handle;\n',
     '    g_call_return_unwind = 0;\n'
     '    g_thread_switch = false;\n'
     '    gbarecomp::runtime_arm::g_bus_handle = bus_handle;\n',
     'Thread switch in an interrupt: no switch at a start'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     'extern "C" void runtime_dispatch_miss(uint32_t target_pc) {\n'
     '    const std::uint32_t entry_pc = target_pc & ~1u;\n',
     'extern "C" void runtime_dispatch_miss(uint32_t target_pc) {\n'
     '    if (g_call_return_unwind) return;          // Retro-Recomp: the host frames unwind, the next loop dispatches\n'
     '    const std::uint32_t entry_pc = target_pc & ~1u;\n',
     'Thread switch in an interrupt: the code left behind misses nothing'),
    ('src/runtime/runtime_arm_default_aborts.cpp',
     '    for (;;) {\n'
     '        // Sync interp -> g_cpu (pre-execution state) so the fingerprint ring,\n',
     '    for (;;) {\n'
     '        if (max_instrs == 0u && g_call_return_unwind) { yielded = true; break; }   // Retro-Recomp: the next loop dispatches\n'
     '        // Sync interp -> g_cpu (pre-execution state) so the fingerprint ring,\n',
     'Thread switch in an interrupt: the bridge unwinds as the generated code does'),
    ('src/runtime/runtime.cpp',
     '            runtime_call_return_unwound();\n'
     '            runtime_dispatch(g_cpu.R[15]);\n'
     '        }\n'
     '        ++taken;\n',
     '            runtime_call_return_unwound();\n'
     '            runtime_dispatch(g_cpu.R[15]);\n'
     '        }\n'
     '        runtime_call_return_unwound();          // Retro-Recomp: what looks at the CPU between two steps sees the new thread\n'
     '        ++taken;\n',
     'Thread switch in an interrupt: the runner sees the new thread'),
    # Bit 4 of the CPSR is always 1 on the ARM7TDMI (the SingleStepTests vectors of MSR agree): a write that clears the mode field gives user mode.
    # The engine kept a mode of 0. Banjo-Kazooie - Grunty's Revenge writes 0x40000000 there to set the Z flag: the per-VBlank yield, which
    # knows user and system mode only, then never came, and a run went on for thousands of frames past its end (27 Dec 2026).
    ('src/armv4t/runtime_arm.cpp',
     '    uint32_t old_cpsr = g_cpu.cpsr;\n'
     '    uint32_t new_cpsr = (old_cpsr & ~bytewise) | (value & bytewise);\n',
     '    uint32_t old_cpsr = g_cpu.cpsr;\n'
     '    uint32_t new_cpsr = (old_cpsr & ~bytewise) | ((value | 0x10u) & bytewise);          // Retro-Recomp: bit 4 of the mode is always 1\n',
     'Mode bit 4 of the CPSR is always 1 (generated code)'),
    ('external/arm-recomp-core/profiles/armv4t_gba/interpreter.cpp',
     '            if (!privileged) byte_mask &= 0xFF000000u;\n',
     '            if (!privileged) byte_mask &= 0xFF000000u;\n'
     '            src |= 0x10u;          // Retro-Recomp: bit 4 of the mode is always 1\n',
     'Mode bit 4 of the CPSR is always 1 (interpreter)'),
    # A match on the link cable, with the BIOS the game was made with: the player's own, emibios or a changed emibios (gba_bios.py). The game names its
    # SHA-1 (`--bios-sha1`), the check of the image it carries stays.
    ('src/runtime/runtime.cpp',
     '                bios.sha1_hex()!=gba::GbaBios::kExpectedSha1)\n',
     '                bios.sha1_hex()!=(args.bios_sha1.empty() ? std::string(gba::GbaBios::kExpectedSha1) : args.bios_sha1))   // Retro-Recomp: the game\'s own BIOS\n',
     'the BIOS of a match is the one the game was made with'),
)
