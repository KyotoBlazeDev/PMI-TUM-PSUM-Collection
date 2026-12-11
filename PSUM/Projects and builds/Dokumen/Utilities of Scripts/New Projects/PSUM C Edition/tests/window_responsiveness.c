/* Standalone Win32 regression harness; no WMI queries or report file writes. */
#define PSUM_TEST_SLOW_REPORT
#include "../psum/ui/app.c"
#include "../psum/analysis/health.c"

static volatile LONG collections;
static int failures;
static DWORD ui_thread_id;
bool collect_all(PsumSnapshot *s) {
    InterlockedIncrement(&collections);
    Sleep(2000); /* A slow provider must not block caption or resize messages. */
    ZeroMemory(s,sizeof(*s));
    return false;
}
bool history_append_snapshot(const PsumSnapshot *s) {(void)s;return false;}
bool history_get_path(wchar_t *path,size_t cap) {(void)path;(void)cap;return false;}
static void check(bool ok,const char *name) {
    printf("%s: %s\n",ok?"PASS":"FAIL",name);
    if(!ok)failures++;
}
static DWORD WINAPI exercise(void *unused) {
    (void)unused;
    HWND w=NULL;
    for(int i=0;i<100 && !w;i++){w=FindWindowW(L"PsumCWindow",NULL);Sleep(20);}
    if(!w){failures++;PostThreadMessageW(ui_thread_id,WM_QUIT,0,0);return 1;}
    for(int i=0;i<100 && !InterlockedCompareExchange(&collections,0,0);i++)Sleep(20);
    DWORD_PTR result;
    check(SendMessageTimeoutW(w,WM_NULL,0,0,SMTO_ABORTIFHUNG,250,&result)!=0,
          "window responds while battery collection is blocked");
    check(!IsWindowEnabled(GetDlgItem(w,ID_REFRESH)),"refresh disabled while collecting");
    SendMessageTimeoutW(w,WM_COMMAND,ID_REFRESH,0,SMTO_ABORTIFHUNG,250,&result);
    check(InterlockedCompareExchange(&collections,0,0)==1,"duplicate refresh ignored");
    SetWindowPos(w,NULL,0,0,360,600,SWP_NOMOVE|SWP_NOZORDER|SWP_NOACTIVATE);
    RECT settings,close,details,combo;
    GetWindowRect(GetDlgItem(w,ID_SETTINGS),&settings);
    GetWindowRect(GetDlgItem(w,ID_CLOSE),&close);
    GetWindowRect(GetDlgItem(w,ID_DETAILS),&details);
    GetWindowRect(GetDlgItem(w,ID_PACK),&combo);
    check(settings.right<=close.left,"narrow footer does not overlap");
    check(details.bottom<=combo.top,"narrow pack selector wraps below details");
    for(int i=0;i<200 && !IsWindowEnabled(GetDlgItem(w,ID_REFRESH));i++)Sleep(20);
    check(IsWindowEnabled(GetDlgItem(w,ID_REFRESH)),"refresh completion restores controls");
    SendMessageTimeoutW(w,WM_COMMAND,ID_REPORT,0,SMTO_ABORTIFHUNG,250,&result);
    check(!IsWindowEnabled(GetDlgItem(w,ID_REPORT)),"report disabled while generating");
    check(SendMessageTimeoutW(w,WM_NULL,0,0,SMTO_ABORTIFHUNG,250,&result)!=0,
          "window responds while battery report process is running");
    for(int i=0;i<200 && !IsWindowEnabled(GetDlgItem(w,ID_REPORT));i++)Sleep(20);
    check(IsWindowEnabled(GetDlgItem(w,ID_REPORT)),"report completion restores controls");
    SendMessageTimeoutW(w,WM_COMMAND,ID_REFRESH,0,SMTO_ABORTIFHUNG,250,&result);
    check(SendMessageTimeoutW(w,WM_CLOSE,0,0,SMTO_ABORTIFHUNG,250,&result)!=0,
          "close responds during collection");
    return 0;
}
int main(void) {
    ui_thread_id=GetCurrentThreadId();
    HANDLE tester=CreateThread(NULL,0,exercise,NULL,0,NULL);
    if(!tester)return 1;
    run_app(GetModuleHandleW(NULL),SW_HIDE);
    WaitForSingleObject(tester,10000);
    CloseHandle(tester);
    return failures?1:0;
}
