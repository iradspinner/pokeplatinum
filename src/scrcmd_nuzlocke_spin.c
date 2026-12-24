#include "scrcmd_nuzlocke_spin.h"

#include <nitro.h>

#include "field/field_system.h"

#include "field_script_context.h"
#include "field_system.h"
#include "inlines.h"
#include "nuzlocke_spin.h"
#include "pokemon.h"
#include "script_manager.h"
#include "string_template.h"

// Platinum Oxide: the comeback spin's script commands. The rules are in
// src/nuzlocke_spin.c, and the scene is Common_NuzlockeSpin.

BOOL ScrCmd_GetNuzlockeSpin(ScriptContext *ctx)
{
    u16 *state = ScriptContext_GetVarPointer(ctx);
    u16 *number = ScriptContext_GetVarPointer(ctx);
    u32 value;

    *state = NuzlockeSpin_GetState(ctx->fieldSystem->saveData, &value);
    *number = value;

    return FALSE;
}

BOOL ScrCmd_TurnNuzlockeReels(ScriptContext *ctx)
{
    u16 *count = ScriptContext_GetVarPointer(ctx);

    *count = NuzlockeSpin_Turn(ctx->fieldSystem->saveData);
    return FALSE;
}

BOOL ScrCmd_BufferNuzlockeReel(ScriptContext *ctx)
{
    StringTemplate **strTemplate = FieldSystem_GetScriptMemberPtr(ctx->fieldSystem, SCRIPT_MANAGER_STR_TEMPLATE);
    u8 templateArg = ScriptContext_ReadByte(ctx);
    const NuzlockeReel *reel = NuzlockeSpin_GetReel(ScriptContext_GetVar(ctx));
    u16 *species = ScriptContext_GetVarPointer(ctx);
    u16 *gender = ScriptContext_GetVarPointer(ctx);

    StringTemplate_SetLocationName(*strTemplate, templateArg, NuzlockeSpin_GetReelLocationName(reel));
    *species = reel->species;
    *gender = Pokemon_GetGenderOf(reel->species, reel->personality);

    return FALSE;
}

BOOL ScrCmd_GiveNuzlockePrize(ScriptContext *ctx)
{
    u16 reel = ScriptContext_GetVar(ctx);
    u16 *success = ScriptContext_GetVarPointer(ctx);

    *success = NuzlockeSpin_GivePrize(ctx->fieldSystem->saveData, reel);
    return FALSE;
}
