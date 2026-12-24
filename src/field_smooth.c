#include "field_smooth.h"

#include <nitro.h>
#include <string.h>

#include "system.h"

// Platinum Oxide: the in-between pictures of the overworld (field_smooth.h).
//
// One pass of the main loop is one step of the game and lasts two refreshes:
//
//   first refresh:  the field's logic, then the halfway picture
//   second refresh: the real picture, then the tasks that move everybody
//
// Vanilla draws the real picture in the first refresh and shows it at the end
// of the second, so the real picture is still shown at the same moment as
// before, and the halfway one fills the refresh in which vanilla repeats the
// old picture.
//
// Before each halfway picture the last step's times say whether two will fit.
// When they will not, or when something is on screen that is drawn outside the
// field's own drawing (a particle, a cut-in, a cutscene model), smoothing holds
// off and the loop is vanilla's.

// A bigger jump than this in one step is a teleport and is not blended. The
// fastest movement covers one tile, 16 units, in a step.
#define MAX_BLEND_DISTANCE (24 * FX32_ONE)

#define HOLD_OFF_FOREIGN_DRAW 4
#define HOLD_OFF_LATE_MIN     4
#define HOLD_OFF_LATE_MAX     480
#define CLEAN_STEPS_TO_TRUST  60

#define LINES_PER_REFRESH 263
#define FIRST_VBLANK_LINE 192
#define SPARE_LINES       10 // for the 3D hardware to finish what it was sent

// More than the field can have in sight at once: up to 64 people and signs, and
// their shadows, grass and the like.
#define MAX_SLOTS 128 // a power of two

// Where something was when it was last drawn, by the address of the thing. Kept
// here and not in the things themselves, because the field's heap has no room to
// spare: 16 bytes more in each was enough to crash the starters' scene on Route
// 201 (2026-12-24).
typedef struct SmoothSlot {
    const void *owner;
    u32 step; // the step it was drawn in
    VecFx32 pos;
} SmoothSlot;

enum FieldSmoothPhase {
    PHASE_NONE = 0,
    PHASE_HALFWAY,
    PHASE_REAL,
};

typedef struct FieldSmooth {
    BOOL enabled;
    enum FieldSmoothPhase phase;
    u32 step; // counts real pictures
    BOOL drewReal; // a real picture was drawn in this pass of the main loop
    BOOL drewRealLast; // and in the one before
    BOOL drewHalfway; // a halfway picture was drawn in this pass
    int holdOff; // steps to go before smoothing again
    int lateHoldOff; // how long the next late step holds off
    int cleanSteps;
    int drawStart; // times, in screen lines since the step began
    int realEnd;
    int realCost; // how long the last real picture took
    int tasksCost; // and everything after it in the step
    const void *owner;
    FieldSmoothDrawFunc realDraw;
    void *realDrawContext;
    u32 halfwayCount; // these three are read by tools/oxide/savemaker/smooth.py only
    u32 lateCount;
    u32 passes;
} FieldSmooth;

static FieldSmooth sFieldSmooth = { .step = 1, .lateHoldOff = HOLD_OFF_LATE_MIN };
static SmoothSlot sSlots[MAX_SLOTS];

// Called as each pass of the main loop begins.
void FieldSmooth_SetEnabled(BOOL enabled)
{
    sFieldSmooth.passes++;
    sFieldSmooth.enabled = enabled;
}

BOOL FieldSmooth_IsEnabled(void)
{
    return sFieldSmooth.enabled;
}

static int LinesSinceStepBegan(void)
{
    int line = GX_GetVCount() - FIRST_VBLANK_LINE;

    if (line < 0) {
        line += LINES_PER_REFRESH;
    }

    return gSystem.frameCounter * LINES_PER_REFRESH + line;
}

// The halfway picture needs a real one just before it, to know where everything
// was. It has to be done by the first refresh, and the real one and the tasks
// by the second.
BOOL FieldSmooth_CanDrawHalfway(void)
{
    const int limit = LINES_PER_REFRESH - SPARE_LINES;

    return sFieldSmooth.enabled
        && sFieldSmooth.drewRealLast
        && sFieldSmooth.holdOff == 0
        && LinesSinceStepBegan() + sFieldSmooth.realCost <= limit
        && sFieldSmooth.realCost + sFieldSmooth.tasksCost <= limit;
}

BOOL FieldSmooth_IsHalfway(void)
{
    return sFieldSmooth.phase == PHASE_HALFWAY;
}

void FieldSmooth_BeginHalfway(void)
{
    sFieldSmooth.phase = PHASE_HALFWAY;
    sFieldSmooth.drewHalfway = TRUE;
    sFieldSmooth.halfwayCount++;
}

void FieldSmooth_BeginReal(void)
{
    sFieldSmooth.phase = PHASE_REAL;
    sFieldSmooth.drewReal = TRUE;
    sFieldSmooth.drawStart = LinesSinceStepBegan();
    sFieldSmooth.step++;
}

void FieldSmooth_EndDraw(void)
{
    if (sFieldSmooth.phase == PHASE_REAL) {
        sFieldSmooth.realEnd = LinesSinceStepBegan();
        sFieldSmooth.realCost = sFieldSmooth.realEnd - sFieldSmooth.drawStart;
    }

    sFieldSmooth.phase = PHASE_NONE;
    sFieldSmooth.owner = NULL;
}

// Leaves the real picture for the main loop to draw after the next refresh.
void FieldSmooth_DrawRealLater(FieldSmoothDrawFunc draw, void *context)
{
    sFieldSmooth.realDraw = draw;
    sFieldSmooth.realDrawContext = context;
}

BOOL FieldSmooth_IsRealPending(void)
{
    return sFieldSmooth.realDraw != NULL;
}

void FieldSmooth_DrawRealNow(void)
{
    FieldSmoothDrawFunc draw = sFieldSmooth.realDraw;

    sFieldSmooth.realDraw = NULL;
    draw(sFieldSmooth.realDrawContext);
}

// The first half took too long for a second picture, so the halfway one stands
// for this step.
void FieldSmooth_DropReal(void)
{
    sFieldSmooth.realDraw = NULL;
}

// Once per pass of the main loop. A late step took a refresh too many, which
// slows the game down. Vanilla has them too, as it loads the next map, so one
// holds smoothing off only briefly, and twice as long each time it soon happens
// again.
void FieldSmooth_EndStep(void)
{
    BOOL late = gSystem.frameCounter > 1;

    sFieldSmooth.lateCount += late;

    if (sFieldSmooth.drewReal) {
        sFieldSmooth.tasksCost = LinesSinceStepBegan() - sFieldSmooth.realEnd;
    }

    if (sFieldSmooth.holdOff > 0) {
        sFieldSmooth.holdOff--;
    }

    if (late && sFieldSmooth.drewHalfway) {
        sFieldSmooth.holdOff = sFieldSmooth.lateHoldOff;
        sFieldSmooth.cleanSteps = 0;

        if (sFieldSmooth.lateHoldOff < HOLD_OFF_LATE_MAX) {
            sFieldSmooth.lateHoldOff *= 2;
        }
    } else if (sFieldSmooth.holdOff == 0 && ++sFieldSmooth.cleanSteps >= CLEAN_STEPS_TO_TRUST) {
        sFieldSmooth.cleanSteps = 0;
        sFieldSmooth.lateHoldOff = HOLD_OFF_LATE_MIN;
    }

    sFieldSmooth.drewRealLast = sFieldSmooth.drewReal;
    sFieldSmooth.drewReal = FALSE;
    sFieldSmooth.drewHalfway = FALSE;
}

// Called by whatever draws in 3D without going through the field's drawing. It
// appears in the real picture only, so the halfway one would make it flicker.
void FieldSmooth_HoldOff(void)
{
    if (sFieldSmooth.holdOff < HOLD_OFF_FOREIGN_DRAW) {
        sFieldSmooth.holdOff = HOLD_OFF_FOREIGN_DRAW;
    }
}

// Names the thing that is about to be drawn, or NULL for what never moves.
void FieldSmooth_SetOwner(const void *owner)
{
    sFieldSmooth.owner = owner;
}

// The thing's slot from the last real picture, or NULL if it was not in it. With
// `claim`, a free slot instead, for this picture. A slot is free once it misses
// a picture, so nothing has to be cleaned up.
static SmoothSlot *FindSlot(const void *owner, BOOL claim)
{
    u32 first = ((u32)owner >> 2) * 0x9E3779B1 >> 25; // spreads the addresses over the 128
    SmoothSlot *spare = NULL;

    for (int i = 0; i < MAX_SLOTS; i++) {
        SmoothSlot *slot = &sSlots[(first + i) % MAX_SLOTS];

        if (slot->owner == owner) {
            return slot;
        }

        if (slot->owner == NULL || sFieldSmooth.step - slot->step > 1) {
            if (spare == NULL) {
                spare = slot;
            }

            if (slot->owner == NULL) {
                break; // never used, so nothing was ever placed past it
            }
        }
    }

    return claim ? spare : NULL;
}

// For a thing that starts over at an address that may have been in use: until
// its next real picture it is new.
void FieldSmooth_Forget(const void *owner)
{
    SmoothSlot *slot = FindSlot(owner, FALSE);

    if (slot != NULL) {
        slot->step = sFieldSmooth.step - 2;
    }
}

static BOOL IsNear(fx32 from, fx32 to)
{
    fx32 delta = to - from;
    return delta <= MAX_BLEND_DISTANCE && delta >= -MAX_BLEND_DISTANCE;
}

// Writes the point between two positions, or the first when they are too far
// apart to be one movement. Returns whether it blended.
BOOL FieldSmooth_Halfway(const VecFx32 *from, const VecFx32 *to, VecFx32 *out)
{
    if (!IsNear(from->x, to->x) || !IsNear(from->y, to->y) || !IsNear(from->z, to->z)) {
        *out = *from;
        return FALSE;
    }

    out->x = from->x + (to->x - from->x) / 2;
    out->y = from->y + (to->y - from->y) / 2;
    out->z = from->z + (to->z - from->z) / 2;
    return TRUE;
}

// Where to draw the thing in the current slot. NULL means not at all: it is
// new in this step, and its texture may still be on its way.
const VecFx32 *FieldSmooth_Place(const VecFx32 *pos, VecFx32 *buffer)
{
    const void *owner = sFieldSmooth.owner;
    SmoothSlot *slot;

    switch (sFieldSmooth.phase) {
    case PHASE_NONE:
        FieldSmooth_HoldOff();
        return pos;

    case PHASE_HALFWAY:
        if (owner == NULL) {
            return pos;
        }

        slot = FindSlot(owner, FALSE);

        if (slot == NULL || slot->step != sFieldSmooth.step) {
            return NULL;
        }

        FieldSmooth_Halfway(&slot->pos, pos, buffer);
        return buffer;

    default:
        if (sFieldSmooth.enabled && owner != NULL) {
            slot = FindSlot(owner, TRUE);

            if (slot != NULL) {
                slot->owner = owner;
                slot->pos = *pos;
                slot->step = sFieldSmooth.step;
            }
        }

        return pos;
    }
}
