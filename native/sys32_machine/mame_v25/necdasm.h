/* Stands for MAME's disassembler header, which the V25's class names and nothing here uses. Original RetroRecomp code: MIT. */
#pragma once

#include <optional>

struct nec_disassembler {
    struct config {
        virtual ~config() {}
        virtual int get_mode() const = 0;
        virtual bool get_decryption_mode() const = 0;
        virtual std::optional<uint32_t> get_cs_base() const = 0;
    };
};
