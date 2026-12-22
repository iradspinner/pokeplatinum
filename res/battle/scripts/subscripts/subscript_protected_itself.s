#include "macros/btlcmd.inc"


// Oxide: the line a protecting move with an answer to contact opens with. It is
// its own subscript so that subscript_missed, which has six such moves, fits
// the script buffer (BATTLE_SCRIPT_SIZE_MAX).
_000:
    // {0} protected itself!
    PrintMessage BattleStrings_Text_PokemonProtectedItself_Ally, TAG_NICKNAME, BTLSCR_DEFENDER
    Wait 
    WaitButtonABTime 30
    End 
