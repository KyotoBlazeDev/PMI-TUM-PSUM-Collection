#define COBJMACROS
#include "psum.h"
#include <objbase.h>

int WINAPI wWinMain(HINSTANCE instance,HINSTANCE previous,PWSTR command_line,int show_command){
    (void)previous;(void)command_line;
    SetProcessDPIAware();
    HRESULT hr=CoInitializeEx(NULL,COINIT_MULTITHREADED);
    if(FAILED(hr)){MessageBoxW(NULL,L"COM initialization failed.",L"PSUM",MB_ICONERROR);return 1;}
    hr=CoInitializeSecurity(NULL,-1,NULL,NULL,RPC_C_AUTHN_LEVEL_DEFAULT,RPC_C_IMP_LEVEL_IMPERSONATE,NULL,EOAC_NONE,NULL);
    if(FAILED(hr) && hr!=RPC_E_TOO_LATE){CoUninitialize();return 1;}
    int result=run_app(instance,show_command);CoUninitialize();return result;
}
