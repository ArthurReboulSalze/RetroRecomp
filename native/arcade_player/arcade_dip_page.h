/* The DIP switch page of the machines on the arcade player: the set's own switches (arcade_game.dips) with MAME's English names. MIT, Retro-Recomp. */
#ifndef ARCADE_DIP_PAGE_H
#define ARCADE_DIP_PAGE_H
#include "hostkit/hostkit.h"
extern const RrhkPage arcade_dip_page;
/* Given by the window adapter: the switches as they are now go to the preferences. */
void arcade_dips_store(void);
#endif
