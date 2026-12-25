#include "macros/scrcmd.inc"
#include "res/text/bank/route_217_west_house.h"


    ScriptEntry Route217WestHouse_Hiker
    ScriptEntryEnd

Route217WestHouse_Hiker:
    PlaySE SE_CONFIRM_sseq_3
    LockAll
    FacePlayer
    GoToIfSet FLAG_RECEIVED_ROUTE_217_WEST_HOUSE_ICICLE_PLATE, Route217WestHouse_IFoundIciclePlate
    // Oxide (Ian, 2026-12-25): he lost his Heavy-Duty Boots, not Rock Climb, which a store
    // sells now. They lie in the ball that held it, so its flag says they were found, even
    // when a Pokemon is wearing them.
    GoToIfSet FLAG_OBTAINED_ROUTE_217_HM08, Route217WestHouse_TryGiveIciclePlate
    Message Route217WestHouse_Text_ILostMyBoots
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route217WestHouse_IFoundIciclePlate:
    Message Route217WestHouse_Text_IFoundIciclePlate
    WaitButton
    CloseMessage
    ReleaseAll
    End

Route217WestHouse_TryGiveIciclePlate:
    Message Route217WestHouse_Text_YouFoundMyBoots
    SetVar VAR_0x8004, ITEM_ICICLE_PLATE
    SetVar VAR_0x8005, 1
    GoToIfCannotFitItem VAR_0x8004, VAR_0x8005, VAR_RESULT, Route217WestHouse_BagIsFull
    Common_GiveItemQuantity
    SetFlag FLAG_RECEIVED_ROUTE_217_WEST_HOUSE_ICICLE_PLATE
    GoTo Route217WestHouse_IFoundIciclePlate

Route217WestHouse_BagIsFull:
    Common_MessageBagIsFull
    CloseMessage
    ReleaseAll
    End
