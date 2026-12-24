#ifndef POKEPLATINUM_FIELD_SMOOTH_H
#define POKEPLATINUM_FIELD_SMOOTH_H

#include <nitro/fx/fx.h>

// Platinum Oxide: a 60 pictures a second overworld at the normal game speed.
//
// The game runs one step of its logic for every two screen refreshes, and
// vanilla draws one picture per step. With smoothing on, the field draws two:
// first a picture halfway between the last step and this one, then the real
// one. Nothing but the drawing knows about it, so walking, scripts, timers and
// music keep their speed. src/field_smooth.c has the details.

// Where something was when it was last drawn. Everything that moves in the
// field carries one, and it must start out zeroed.
typedef struct SmoothSlot {
    VecFx32 pos;
    u32 step; // the step it was drawn in; 0 for never
} SmoothSlot;

typedef void (*FieldSmoothDrawFunc)(void *context);

void FieldSmooth_SetEnabled(BOOL enabled);
BOOL FieldSmooth_IsEnabled(void);
BOOL FieldSmooth_CanDrawHalfway(void);
BOOL FieldSmooth_IsHalfway(void);
void FieldSmooth_BeginHalfway(void);
void FieldSmooth_BeginReal(void);
void FieldSmooth_EndDraw(void);
void FieldSmooth_DrawRealLater(FieldSmoothDrawFunc draw, void *context);
BOOL FieldSmooth_IsRealPending(void);
void FieldSmooth_DrawRealNow(void);
void FieldSmooth_DropReal(void);
void FieldSmooth_EndStep(void);
void FieldSmooth_HoldOff(void);
void FieldSmooth_SetSlot(SmoothSlot *slot);
const VecFx32 *FieldSmooth_Place(const VecFx32 *pos, VecFx32 *buffer);
BOOL FieldSmooth_Halfway(const VecFx32 *from, const VecFx32 *to, VecFx32 *out);

#endif // POKEPLATINUM_FIELD_SMOOTH_H
