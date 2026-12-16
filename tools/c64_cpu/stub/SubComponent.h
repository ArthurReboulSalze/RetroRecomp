#pragma once
// Standalone stand-in for the machine's SubComponent: Peddle needs nothing of the C64 itself (its bus is read()/write()).
#include "BasicTypes.h"
namespace vc64 {
class C64;
class SubComponent {
public:
    SubComponent(C64 &) { }
    virtual ~SubComponent() = default;
};
}
