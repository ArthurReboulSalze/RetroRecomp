// What Moira tells its host and we have no use for (MIT, ours). Included where vamiga::moira::Moira's bus functions are.
void Moira::cpuDidReset() {}
void Moira::cpuDidHalt() {}
void Moira::willExecute(const char *, Instr, Mode, Size, u16) {}
void Moira::didExecute(const char *, Instr, Mode, Size, u16) {}
void Moira::willExecute(M68kException, u16) {}
void Moira::didExecute(M68kException, u16) {}
void Moira::willInterrupt(u8) {}
void Moira::didJumpToVector(int, u32) {}
void Moira::didChangeCACR(u32) {}
void Moira::didChangeCAAR(u32) {}
void Moira::didReachSoftstop(u32) {}
void Moira::didReachBreakpoint(u32) {}
void Moira::didReachWatchpoint(u32) {}
void Moira::didReachCatchpoint(u8) {}
void Moira::didReachSoftwareTrap(u32) {}
void Moira::didLogInstruction(const Registers &) {}
