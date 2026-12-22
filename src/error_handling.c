#include "error_handling.h"

#include <nitro.h>
#include <string.h>

#include "comm_manager.h"
#include "error_message_reset.h"

#ifdef OXIDE_SELFTEST
#include "self_test.h"
#endif

void ErrorHandling_AssertFail(void);

void ErrorHandling_AssertFail(void)
{
#ifdef OXIDE_SELFTEST
    SelfTest_LogAssert(0);
#endif

    if (CommManager_IsInitialized() && (OS_GetProcMode() != OS_PROCMODE_IRQ)) {
        ErrorMessageReset_PrintErrorAndReset();
    }
}
