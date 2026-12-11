/* Optional read-only hardware smoke test. Does not print identifiers or write history. */
#include <stdio.h>
#include "../psum/psum.h"
#include <objbase.h>
int main(void) {
    HRESULT hr=CoInitializeEx(NULL,COINIT_MULTITHREADED);
    if (FAILED(hr)) return 1;
    hr=CoInitializeSecurity(NULL,-1,NULL,NULL,RPC_C_AUTHN_LEVEL_DEFAULT,
                            RPC_C_IMP_LEVEL_IMPERSONATE,NULL,EOAC_NONE,NULL);
    if (FAILED(hr) && hr!=RPC_E_TOO_LATE) {CoUninitialize();return 1;}
    bool available=true;
    for (int i=0;i<3;i++) {
        PsumSnapshot s={0};
        ULONGLONG started=GetTickCount64();
        collect_all(&s);
        printf("Read %d: Windows=%d Lenovo=%d packs=%zu elapsed=%llu ms\n",
               i+1,s.windows_available,s.lenovo_available,s.count,GetTickCount64()-started);
        fflush(stdout);
        for (size_t j=0;j<s.count;j++)
        {
            printf("Pack %zu: verified FRU=%d, unverified cached FRU=%d\n",j+1,
                   s.batteries[j].fru[0]!=0,s.batteries[j].cached_lenovo_fru[0]!=0);
            printf("Lenovo details present: health=%d chemistry=%d firmware=%d barcode=%d\n",
                   s.batteries[j].lenovo_health[0]!=0,s.batteries[j].chemistry[0]!=0,
                   s.batteries[j].firmware[0]!=0,s.batteries[j].barcode[0]!=0);
        }
        if (!s.lenovo_available) available=false;
    }
    CoUninitialize();
    return available?0:2;
}
