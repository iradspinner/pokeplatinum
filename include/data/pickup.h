#include "constants/items.h"

#define COMMON_PICKUP_ENTRIES 9

// Platinum Oxide: Pickup can be farmed without end, so it gives only what a
// shop sells or a held Berry already does: status Berries, Poke Balls and
// medicine, with a Sitrus or Lum Berry as the rare find. Never an evolution
// item, a TM, a strong held item or anything that restores PP.
static const u16 sCommonPickupItems[] = {
    ITEM_ORAN_BERRY,
    ITEM_CHERI_BERRY,
    ITEM_PECHA_BERRY,
    ITEM_CHESTO_BERRY,
    ITEM_RAWST_BERRY,
    ITEM_ASPEAR_BERRY,
    ITEM_PERSIM_BERRY,
    ITEM_GREAT_BALL,
    ITEM_HEAL_BALL,
    ITEM_SUPER_POTION,
    ITEM_NET_BALL,
    ITEM_DUSK_BALL,
    ITEM_HYPER_POTION,
    ITEM_ULTRA_BALL,
    ITEM_FULL_HEAL,
    ITEM_QUICK_BALL,
    ITEM_TIMER_BALL,
    ITEM_MAX_POTION,
};

static const u16 sRarePickupItems[] = {
    ITEM_SUPER_POTION,
    ITEM_HONEY,
    ITEM_HONEY,
    ITEM_SITRUS_BERRY,
    ITEM_SITRUS_BERRY,
    ITEM_LUM_BERRY,
    ITEM_SITRUS_BERRY,
    ITEM_LUM_BERRY,
    ITEM_SITRUS_BERRY,
    ITEM_LUM_BERRY,
    ITEM_SITRUS_BERRY,
};

static const u8 sCommonPickupRate[] = {
    30,
    40,
    50,
    60,
    70,
    80,
    90,
    94,
    98,
};

static const u8 sHoneyGatherRate[] = {
    5,
    10,
    15,
    20,
    25,
    30,
    35,
    40,
    45,
    50,
};
