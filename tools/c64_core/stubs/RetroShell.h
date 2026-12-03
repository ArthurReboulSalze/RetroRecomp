/* Retro-Recomp (MIT): the C64 machine is built without VirtualC64's command shell. The core holds three of them and speaks to them
   in a few places; this component takes their place and does nothing. Written by us, nothing copied from RetroShell/. */
#pragma once

#include "SubComponent.h"

namespace vc64 {

enum class RSKey : long { RETURN };

struct RrNoInfo { void record() const { } };

class RetroShell final : public SubComponent {

    Descriptions descriptions = {
        { .type = Class::RetroShell, .name = "NoShell0", .description = "No shell", .shell = "" },
        { .type = Class::RetroShell, .name = "NoShell1", .description = "No shell", .shell = "" },
        { .type = Class::RetroShell, .name = "NoShell2", .description = "No shell", .shell = "" }
    };

    Options options = { };

public:

    using SubComponent::SubComponent;
    RetroShell &operator=(const RetroShell &) { return *this; }

    bool isDirty = false;
    RrNoInfo info;

    const Descriptions &getDescriptions() const override { return descriptions; }
    const Options &getOptions() const override { return options; }
    template <class T> void serialize(T &) { } SERIALIZERS(serialize);

    template <class... T> void press(T &&...) { }
    template <class T> RetroShell &operator<<(const T &) { return *this; }
    void exec() { }
    void serviceEvent() { }
};

}
