/* Retro-Recomp (MIT): the C64 machine is built without VirtualC64's network servers (RemoteServers/, httplib.h, json.h).
   This component takes their place and does nothing. Written by us, nothing copied from RemoteServers/. */
#pragma once

#include "RetroShell.h"

namespace vc64 {

class RemoteManager final : public SubComponent {

    Descriptions descriptions = {
        { .type = Class::RemoteManager, .name = "NoServers", .description = "No remote servers", .shell = "" }
    };

    Options options = { };

public:

    using SubComponent::SubComponent;

    RrNoInfo info;

    const Descriptions &getDescriptions() const override { return descriptions; }
    const Options &getOptions() const override { return options; }
    template <class T> void serialize(T &) { } SERIALIZERS(serialize);

    void update() { }
};

}
