#include "../psum.h"
#include "../resource.h"
#include <commctrl.h>
#include <shellapi.h>
#include <stdio.h>
#include <objbase.h>

#define ID_PACK 101
#define ID_DETAILS 102
#define ID_REFRESH 103
#define ID_COPY 104
#define ID_REPORT 105
#define ID_SETTINGS 106
#define ID_ABOUT 107
#define ID_CLOSE 108
#define ID_LIST 109
#define ID_PROGRESS 110
#define ID_REPLACED 111
#define ID_PACK_ICON 112
#define WM_REPORT_COMPLETE (WM_APP+1)

static PsumSnapshot snapshot;
static size_t selected_pack;
static bool show_details=true, show_ids=false, replacement_mode=false;
static HWND main_window, pack_combo, pack_icon, detail_check, replacement_check, warning_text, meter, meter_label, list, status_bar;
static HINSTANCE app_instance;
static HFONT title_font;
static HANDLE refresh_thread;
static PsumSnapshot pending_snapshot;
static bool pending_history_saved, pending_replacement_mode;
static HRESULT pending_refresh_result;
static bool report_in_progress;
#define REFRESH_TIMER 1

typedef struct ReportJob {
    HWND notify_window;
    wchar_t path[MAX_PATH];
} ReportJob;

static void set_font(HWND h, HFONT f) { SendMessageW(h,WM_SETFONT,(WPARAM)f,TRUE); }
static void format_number(wchar_t *out,size_t cap,double n,const wchar_t *unit,int digits) {
    if (n < 0) lstrcpynW(out,L"N/A",(int)cap);
    else if (digits==0) swprintf_s(out,cap,L"%.0f%s",n,unit);
    else if (digits==1) swprintf_s(out,cap,L"%.1f%s",n,unit);
    else swprintf_s(out,cap,L"%.2f%s",n,unit);
}
static void mask_id(const wchar_t *source,wchar_t *out,size_t cap) {
    size_t n=wcslen(source);
    if (show_ids || n<=4) lstrcpynW(out,source[0]?source:L"N/A",(int)cap);
    else swprintf_s(out,cap,L"••••%s",source+n-4);
}
static void add_row(const wchar_t *name,const wchar_t *value) {
    LVITEMW item={0}; item.mask=LVIF_TEXT; item.iItem=ListView_GetItemCount(list); item.pszText=(LPWSTR)name;
    int row=ListView_InsertItem(list,&item); ListView_SetItemText(list,row,1,(LPWSTR)value);
}
static const wchar_t *state_for(const BatteryData *b) {
    if (b->discharging) return L"Discharging";
    if (b->charging) return L"Charging";
    if (b->remaining_pct>=95) return L"Full";
    return b->status[0]?b->status:L"Unknown";
}
static int icon_for(const BatteryData *b) {
    if (!b) return IDI_PSUM_NONE;
    BatteryHealth h=analyze_health(b);
    if ((!replacement_mode && !b->stale_lenovo_snapshot && lstrcmpiW(b->lenovo_health,L"Red")==0) ||
        (h.capacity_known && h.capacity_pct<60.0)) return IDI_PSUM_ERROR;
    if (b->charging) return IDI_PSUM_CHARGING;
    if (b->remaining_pct<0) return IDI_PSUM_UNKNOWN;
    if (b->discharging && b->remaining_pct<=10) return IDI_PSUM_ERROR;
    if (b->remaining_pct<=33) return IDI_PSUM_LOW;
    if (b->remaining_pct<=66) return IDI_PSUM_HALF;
    return IDI_PSUM_FULL;
}
static void update_battery_icon(void) {
    const BatteryData *b=snapshot.count?&snapshot.batteries[selected_pack<snapshot.count?selected_pack:0]:NULL;
    int resource=icon_for(b);
    HICON large=(HICON)LoadImageW(app_instance,MAKEINTRESOURCEW(resource),IMAGE_ICON,32,32,LR_DEFAULTCOLOR|LR_SHARED);
    HICON small_icon=(HICON)LoadImageW(app_instance,MAKEINTRESOURCEW(resource),IMAGE_ICON,16,16,LR_DEFAULTCOLOR|LR_SHARED);
    SendMessageW(pack_icon,STM_SETICON,(WPARAM)large,0);
    SendMessageW(main_window,WM_SETICON,ICON_BIG,(LPARAM)large);
    SendMessageW(main_window,WM_SETICON,ICON_SMALL,(LPARAM)small_icon);
}
static void paint_view(void) {
    ListView_DeleteAllItems(list);
    if (!snapshot.count) { SendMessageW(meter,PBM_SETPOS,0,0); SetWindowTextW(meter_label,L"N/A"); add_row(L"Battery data",L"Unavailable"); update_battery_icon(); return; }
    if (selected_pack>=snapshot.count) selected_pack=0;
    BatteryData *b=&snapshot.batteries[selected_pack]; BatteryHealth h=analyze_health(b);
    bool stale=b->stale_lenovo_snapshot || replacement_mode;
    wchar_t v[512], masked[PSUM_TEXT];
    int pct=b->remaining_pct>=0?b->remaining_pct:(snapshot.count==1 && snapshot.system_power.BatteryLifePercent<=100?snapshot.system_power.BatteryLifePercent:-1);
    SendMessageW(meter,PBM_SETPOS,pct<0?0:pct,0);
    if (pct<0) swprintf_s(v,512,L"N/A%s",b->charging?L"  (charging)":L"");
    else swprintf_s(v,512,L"%d%%%s",pct,b->charging?L"  (charging)":L"");
    SetWindowTextW(meter_label,v);
    add_row(L"Current power source",snapshot.system_power.ACLineStatus==1?L"AC power":snapshot.system_power.ACLineStatus==0?L"Battery":L"Unknown");
    if (!show_details) { add_row(L"Total power remaining",v); update_battery_icon(); return; }
    add_row(L"Battery state",state_for(b)); add_row(L"Battery remaining",v);
    format_number(v,512,b->power_w,L" W",2); add_row(L"Power",v);
    swprintf_s(v,512,L"%zu",snapshot.count); add_row(L"Packs",v);
    add_row(L"Low battery",L"20% (display only)"); add_row(L"Critical battery",L"10% (display only)");
    format_number(v,512,b->remaining_wh,L" Wh",2); add_row(L"Remaining",v);
    format_number(v,512,b->full_wh,L" Wh",2); add_row(L"Full charge",v);
    format_number(v,512,b->design_wh,L" Wh",2); add_row(L"Design",v);
    if (h.fill_known) format_number(v,512,h.energy_fill_pct,L"%",1); else lstrcpyW(v,L"N/A"); add_row(L"Energy fill",v);
    if (h.capacity_known) swprintf_s(v,512,L"%.2f%% [%s]",h.capacity_pct,h.classification); else swprintf_s(v,512,L"N/A [%s]",h.classification); add_row(L"Capacity health",v);
    add_row(L"Lenovo health",stale?L"Ignored (battery replacement)":b->lenovo_health[0]?b->lenovo_health:L"N/A");
    if (stale && !b->cycle_from_windows) lstrcpyW(v,L"Ignored (cached Lenovo value)"); else swprintf_s(v,512,b->cycle_count>=0?L"%d":L"N/A",b->cycle_count); add_row(L"Cycles",v);
    format_number(v,512,b->temperature_c,L" °C",1); add_row(L"Temperature",v);
    format_number(v,512,b->voltage_v,L" V",2); add_row(L"Voltage",v);
    add_row(L"Status",b->status[0]?b->status:L"N/A"); add_row(L"Chemistry",b->chemistry[0]?b->chemistry:L"N/A");
    add_row(L"Manufacturer",b->manufacturer[0]?b->manufacturer:L"N/A");
    add_row(L"FRU",b->fru[0]?b->fru:L"N/A");
    if (b->cached_lenovo_fru[0]) {
        swprintf_s(v,512,L"%s (%s)",b->cached_lenovo_fru,
                   stale?L"cached; may belong to replaced battery":L"cached; identity unverified");
        add_row(L"FRU (Lenovo cache)",v);
    }
    add_row(L"Barcode",b->barcode[0]?b->barcode:L"N/A"); mask_id(b->serial,masked,PSUM_TEXT); add_row(L"Serial",masked);
    add_row(L"Firmware",b->firmware[0]?b->firmware:L"N/A"); add_row(L"Source",b->source); add_row(L"Access",L"read-only query");
    if (b->relative_units) add_row(L"Telemetry units",L"Relative; Wh/W calculations disabled for safety");
    if (stale) add_row(L"Replacement status",L"Using current Windows data; cached Lenovo identity fields excluded");
    if (h.inconsistent) add_row(L"Warning",L"Battery readings disagree; capacity health is uncertain.");
    if (ListView_GetItemCount(list)>0) {
        ListView_EnsureVisible(list,0,FALSE);
        ListView_Scroll(list,0,-32767);
    }
    update_battery_icon();
}
/* The UI reads these results only after the worker handle is signaled. */
static DWORD WINAPI collect_worker(void *context) {
    (void)context;
    pending_refresh_result=CoInitializeEx(NULL,COINIT_MULTITHREADED);
    if (FAILED(pending_refresh_result)) return 0;
    collect_all(&pending_snapshot);
    if (pending_replacement_mode)
        for (size_t i=0;i<pending_snapshot.count;i++) pending_snapshot.batteries[i].stale_lenovo_snapshot=true;
    pending_history_saved=history_append_snapshot(&pending_snapshot);
    CoUninitialize();
    return 0;
}
static void refresh_data(void) {
    if (refresh_thread) return;
    if (!SetTimer(main_window,REFRESH_TIMER,50,NULL)) {
        SetWindowTextW(status_bar,L"Could not start refresh; try again.");
        return;
    }
    pending_replacement_mode=replacement_mode;
    refresh_thread=CreateThread(NULL,0,collect_worker,NULL,0,NULL);
    if (!refresh_thread) {
        KillTimer(main_window,REFRESH_TIMER);
        SetWindowTextW(status_bar,L"Could not start refresh; try again.");
        return;
    }
    SetWindowTextW(status_bar,L"Reading WMI…");
    EnableWindow(GetDlgItem(main_window,ID_REFRESH),FALSE);
    EnableWindow(replacement_check,FALSE);
}
static void finish_refresh(void) {
    if (!refresh_thread || WaitForSingleObject(refresh_thread,0)!=WAIT_OBJECT_0) return;
    CloseHandle(refresh_thread); refresh_thread=NULL;
    KillTimer(main_window,REFRESH_TIMER);
    EnableWindow(GetDlgItem(main_window,ID_REFRESH),TRUE);
    EnableWindow(replacement_check,TRUE);
    if (FAILED(pending_refresh_result)) {
        SetWindowTextW(status_bar,L"Battery refresh failed: COM initialization failed.");
        return;
    }
    snapshot=pending_snapshot;
    SendMessageW(pack_combo,CB_RESETCONTENT,0,0);
    for (size_t i=0;i<snapshot.count;i++) { wchar_t label[80]; swprintf_s(label,80,L"Battery #%zu  %s",i+1,state_for(&snapshot.batteries[i])); SendMessageW(pack_combo,CB_ADDSTRING,0,(LPARAM)label); }
    if (snapshot.count) SendMessageW(pack_combo,CB_SETCURSEL,(WPARAM)(selected_pack<snapshot.count?selected_pack:0),0);
    SetWindowTextW(warning_text,replacement_mode?L"Replacement mode: cached Lenovo health and cycle values are ignored for this session.":snapshot.warning);
    paint_view();
    if (!snapshot.count) SetWindowTextW(status_bar,L"Battery data unavailable; history not written");
    else if (!pending_history_saved) SetWindowTextW(status_bar,L"Updated; history could not be saved");
    else SetWindowTextW(status_bar,snapshot.windows_available?L"Updated (live Windows WMI) · history saved":L"Updated (snapshot) · history saved");
    EnableWindow(GetDlgItem(main_window,ID_REFRESH),TRUE);
}
static void copy_report(void) {
    size_t cap=32768, used=0; wchar_t *text=HeapAlloc(GetProcessHeap(),HEAP_ZERO_MEMORY,cap*sizeof(wchar_t));
    if (!text) return; used+=swprintf_s(text+used,cap-used,L"PSUM C Edition\r\n\r\n");
    int rows=ListView_GetItemCount(list); for(int i=0;i<rows;i++){ wchar_t a[128],b[512]; ListView_GetItemText(list,i,0,a,128); ListView_GetItemText(list,i,1,b,512); used+=swprintf_s(text+used,cap-used,L"%-24s %s\r\n",a,b); }
    bool copied=false;
    if(OpenClipboard(main_window)){
        size_t bytes=(used+1)*sizeof(wchar_t); HGLOBAL mem=GlobalAlloc(GMEM_MOVEABLE,bytes);
        if(mem){
            void *p=GlobalLock(mem);
            if(p){CopyMemory(p,text,bytes);GlobalUnlock(mem);
                if(EmptyClipboard() && SetClipboardData(CF_UNICODETEXT,mem)){copied=true;mem=NULL;}}
            if(mem)GlobalFree(mem);
        }
        CloseClipboard();
    }
    SetWindowTextW(status_bar,copied?L"Copied report to clipboard":L"Could not copy report to clipboard");
    HeapFree(GetProcessHeap(),0,text);
}
static DWORD WINAPI report_worker(void *context) {
    ReportJob *job=context;
    wchar_t args[MAX_PATH+80];
#ifdef PSUM_TEST_SLOW_REPORT
    lstrcpyW(args,L"/c ping -n 3 127.0.0.1 >nul");
    const wchar_t *program=L"cmd.exe";
#else
    swprintf_s(args,MAX_PATH+80,L"/batteryreport /output \"%s\"",job->path);
    const wchar_t *program=L"powercfg.exe";
#endif
    SHELLEXECUTEINFOW se={sizeof(se)};
    se.fMask=SEE_MASK_NOCLOSEPROCESS|SEE_MASK_NOASYNC|SEE_MASK_FLAG_NO_UI;
    se.lpFile=program;se.lpParameters=args;se.nShow=SW_HIDE;
    bool ok=ShellExecuteExW(&se)!=FALSE && se.hProcess!=NULL;
    if(ok){
        WaitForSingleObject(se.hProcess,INFINITE);
        DWORD exit_code=1;
        ok=GetExitCodeProcess(se.hProcess,&exit_code)!=FALSE && exit_code==0;
        CloseHandle(se.hProcess);
    }
    if(!PostMessageW(job->notify_window,WM_REPORT_COMPLETE,ok,(LPARAM)job))
        HeapFree(GetProcessHeap(),0,job);
    return 0;
}
static void battery_report(void) {
    if(report_in_progress)return;
    ReportJob *job=HeapAlloc(GetProcessHeap(),HEAP_ZERO_MEMORY,sizeof(*job));
    if(!job){MessageBoxW(main_window,L"Windows could not start the battery report.",L"PSUM",MB_ICONERROR);return;}
    wchar_t temp_dir[MAX_PATH];
    DWORD length=GetTempPathW(MAX_PATH,temp_dir);
    if(!length || length>=MAX_PATH ||
       swprintf_s(job->path,MAX_PATH,L"%spsum-battery-report-%lu.html",temp_dir,GetCurrentProcessId())<0){
        HeapFree(GetProcessHeap(),0,job);MessageBoxW(main_window,L"The battery report path is unavailable.",L"PSUM",MB_ICONERROR);return;
    }
    job->notify_window=main_window;
    HANDLE worker=CreateThread(NULL,0,report_worker,job,0,NULL);
    if(!worker){HeapFree(GetProcessHeap(),0,job);MessageBoxW(main_window,L"Windows could not start the battery report.",L"PSUM",MB_ICONERROR);return;}
    CloseHandle(worker);report_in_progress=true;
    EnableWindow(GetDlgItem(main_window,ID_REPORT),FALSE);
    SetWindowTextW(status_bar,L"Generating battery report…");
}
static void layout(HWND w,int width,int height) {
    int m=14, y=12;
    bool narrow=width<520;
    HDWP layout=BeginDeferWindowPos(18);
#define PLACE(control,x,ypos,cw,ch) layout=DeferWindowPos(layout,(control),NULL,(x),(ypos),max(0,(cw)),max(0,(ch)),SWP_NOZORDER|SWP_NOACTIVATE)
    PLACE(GetDlgItem(w,120),m,y,narrow?width-2*m:width-218,28);
    if(narrow)y+=32;
    PLACE(GetDlgItem(w,ID_ABOUT),width-176,y,76,28);
    PLACE(GetDlgItem(w,121),width-92,y,78,28);
    y+=36;
    PLACE(detail_check,m,y,230,24);
    if(narrow)y+=28;
    PLACE(pack_icon,width-250,y-4,32,32);
    PLACE(pack_combo,width-214,y,200,240);
    y+=28;
    PLACE(replacement_check,m,y,width-2*m,24);
    y+=30;
    PLACE(warning_text,m,y,width-2*m,42); y+=48;
    PLACE(meter,m,y,width-2*m,20); y+=22;
    PLACE(meter_label,m,y,width-2*m,22); y+=27;
    PLACE(list,m,y,width-2*m,height-y-(narrow?116:82));
    int by=height-(narrow?102:68);
    PLACE(GetDlgItem(w,ID_REFRESH),m,by,76,28); PLACE(GetDlgItem(w,ID_COPY),m+82,by,62,28);
    PLACE(GetDlgItem(w,ID_REPORT),m+150,by,118,28);
    if(narrow)by+=34;
    PLACE(GetDlgItem(w,ID_SETTINGS),narrow?m:m+274,by,76,28);
    PLACE(GetDlgItem(w,ID_CLOSE),width-84,by,70,28); PLACE(status_bar,0,height-25,width,25);
    EndDeferWindowPos(layout);
#undef PLACE
    RedrawWindow(w,NULL,NULL,RDW_INVALIDATE|RDW_ERASE|RDW_ALLCHILDREN);
}
static LRESULT CALLBACK wndproc(HWND w,UINT msg,WPARAM wp,LPARAM lp) {
    switch(msg){
    case WM_CREATE:{ main_window=w; HFONT font=(HFONT)GetStockObject(DEFAULT_GUI_FONT); LOGFONTW lf; GetObjectW(font,sizeof(lf),&lf); lf.lfHeight=-20; lf.lfWeight=FW_BOLD; title_font=CreateFontIndirectW(&lf);
        HWND h=CreateWindowW(L"STATIC",L"POWER SIMPLE UTILITY MANAGEMENT",WS_CHILD|WS_VISIBLE,0,0,0,0,w,(HMENU)120,NULL,NULL);set_font(h,title_font);
        h=CreateWindowW(L"STATIC",L"C Edition",WS_CHILD|WS_VISIBLE,0,0,0,0,w,(HMENU)121,NULL,NULL);set_font(h,font);
        CreateWindowW(L"BUTTON",L"About",WS_CHILD|WS_VISIBLE|BS_PUSHBUTTON,0,0,0,0,w,(HMENU)ID_ABOUT,NULL,NULL);
        detail_check=CreateWindowW(L"BUTTON",L"Show details for each battery",WS_CHILD|WS_VISIBLE|BS_AUTOCHECKBOX,0,0,0,0,w,(HMENU)ID_DETAILS,NULL,NULL);SendMessageW(detail_check,BM_SETCHECK,BST_CHECKED,0);
        replacement_check=CreateWindowW(L"BUTTON",L"Battery replaced (ignore Lenovo cache)",WS_CHILD|WS_VISIBLE|BS_AUTOCHECKBOX,0,0,0,0,w,(HMENU)ID_REPLACED,NULL,NULL);
        pack_icon=CreateWindowW(L"STATIC",L"",WS_CHILD|WS_VISIBLE|SS_ICON|SS_CENTERIMAGE,0,0,0,0,w,(HMENU)ID_PACK_ICON,NULL,NULL);
        pack_combo=CreateWindowW(WC_COMBOBOXW,L"",WS_CHILD|WS_VISIBLE|CBS_DROPDOWNLIST,0,0,0,0,w,(HMENU)ID_PACK,NULL,NULL);
        warning_text=CreateWindowW(L"STATIC",L"Ready",WS_CHILD|WS_VISIBLE|SS_LEFT,0,0,0,0,w,NULL,NULL,NULL);
        meter=CreateWindowW(PROGRESS_CLASSW,L"",WS_CHILD|WS_VISIBLE,0,0,0,0,w,(HMENU)ID_PROGRESS,NULL,NULL);SendMessageW(meter,PBM_SETRANGE,0,MAKELPARAM(0,100));
        meter_label=CreateWindowW(L"STATIC",L"N/A",WS_CHILD|WS_VISIBLE|SS_CENTER,0,0,0,0,w,NULL,NULL,NULL);
        list=CreateWindowW(WC_LISTVIEWW,L"",WS_CHILD|WS_VISIBLE|LVS_REPORT|LVS_SINGLESEL,0,0,0,0,w,(HMENU)ID_LIST,NULL,NULL);ListView_SetExtendedListViewStyle(list,LVS_EX_FULLROWSELECT|LVS_EX_DOUBLEBUFFER);
        LVCOLUMNW col={.mask=LVCF_TEXT|LVCF_WIDTH};col.pszText=L"Field";col.cx=190;ListView_InsertColumn(list,0,&col);col.pszText=L"Value";col.cx=390;ListView_InsertColumn(list,1,&col);
        const struct{int id;const wchar_t *t;int bw;} bs[]={{ID_REFRESH,L"Refresh",76},{ID_COPY,L"Copy",62},{ID_REPORT,L"Battery report",118},{ID_SETTINGS,L"Settings",76},{ID_CLOSE,L"Close",70}};for(size_t i=0;i<sizeof(bs)/sizeof(bs[0]);i++)CreateWindowW(L"BUTTON",bs[i].t,WS_CHILD|WS_VISIBLE,0,0,bs[i].bw,28,w,(HMENU)(INT_PTR)bs[i].id,NULL,NULL);
        status_bar=CreateWindowW(STATUSCLASSNAMEW,L"Ready",WS_CHILD|WS_VISIBLE,0,0,0,0,w,NULL,NULL,NULL); for(HWND c=GetWindow(w,GW_CHILD);c;c=GetWindow(c,GW_HWNDNEXT))set_font(c,font); PostMessageW(w,WM_COMMAND,ID_REFRESH,0); return 0;}
    case WM_SIZE: if(wp!=SIZE_MINIMIZED) layout(w,LOWORD(lp),HIWORD(lp)); return 0;
    case WM_TIMER:if(wp==REFRESH_TIMER){finish_refresh();return 0;}break;
    case WM_REPORT_COMPLETE:{
        ReportJob *job=(ReportJob *)lp;
        report_in_progress=false;EnableWindow(GetDlgItem(w,ID_REPORT),TRUE);
        if(wp){ShellExecuteW(w,L"open",job->path,NULL,NULL,SW_SHOWNORMAL);SetWindowTextW(status_bar,L"Battery report generated");}
        else MessageBoxW(w,L"Windows could not generate the battery report.",L"PSUM",MB_ICONERROR);
        HeapFree(GetProcessHeap(),0,job);return 0;}
    case WM_COMMAND: switch(LOWORD(wp)){
        case ID_REFRESH: refresh_data();break; case ID_COPY:copy_report();break; case ID_REPORT:battery_report();break; case ID_CLOSE:DestroyWindow(w);break;
        case ID_DETAILS:show_details=SendMessageW(detail_check,BM_GETCHECK,0,0)==BST_CHECKED;paint_view();break;
        case ID_REPLACED:replacement_mode=SendMessageW(replacement_check,BM_GETCHECK,0,0)==BST_CHECKED;if(replacement_mode)SetWindowTextW(warning_text,L"Replacement mode: cached Lenovo health and cycle values are ignored for this session.");else SetWindowTextW(warning_text,snapshot.warning);paint_view();break;
        case ID_PACK:if(HIWORD(wp)==CBN_SELCHANGE){selected_pack=(size_t)SendMessageW(pack_combo,CB_GETCURSEL,0,0);paint_view();}break;
        case ID_SETTINGS:{wchar_t prompt[768],path[MAX_PATH]=L"Unavailable";history_get_path(path,MAX_PATH);swprintf_s(prompt,768,L"Show complete battery serial numbers for this session?\n\nHistory location:\n%s\n\nHistory contains measurements only. Serial, barcode, FRU, manufacturer, and raw WMI data are never stored.",path);int r=MessageBoxW(w,prompt,L"PSUM Settings",MB_YESNO|MB_ICONINFORMATION);show_ids=r==IDYES;paint_view();break;}
        case ID_ABOUT:MessageBoxW(w,L"PSUM C Edition\nVersion 1.0 · Developed by KyotoBlazeDev\n\nA read-only native Windows battery utility. Independent from and not endorsed by Lenovo.\n\nIcon credits: Battery and plug artwork is derived from Microsoft Windows 95 OSR2 resources via Windows 95 ALL ICONS v1.1 by Vovan29 (CC BY-ND 4.0 pack).",L"About PSUM C Edition",MB_OK|MB_ICONINFORMATION);break;
    }return 0;
    case WM_KEYDOWN:if(wp==VK_F5){refresh_data();return 0;}break;
    case WM_DESTROY:KillTimer(w,REFRESH_TIMER);if(refresh_thread){CloseHandle(refresh_thread);refresh_thread=NULL;}if(title_font)DeleteObject(title_font);PostQuitMessage(0);return 0;}
    return DefWindowProcW(w,msg,wp,lp);
}
int run_app(HINSTANCE instance,int show_command){app_instance=instance;INITCOMMONCONTROLSEX ic={sizeof(ic),ICC_STANDARD_CLASSES|ICC_PROGRESS_CLASS|ICC_LISTVIEW_CLASSES|ICC_BAR_CLASSES};InitCommonControlsEx(&ic);WNDCLASSEXW wc={sizeof(wc)};wc.lpfnWndProc=wndproc;wc.hInstance=instance;wc.hCursor=LoadCursor(NULL,IDC_ARROW);wc.hIcon=LoadIconW(instance,MAKEINTRESOURCEW(IDI_PSUM_FULL));wc.hIconSm=LoadIconW(instance,MAKEINTRESOURCEW(IDI_PSUM_FULL));wc.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);wc.lpszClassName=L"PsumCWindow";RegisterClassExW(&wc);HWND w=CreateWindowExW(0,wc.lpszClassName,L"PSUM C Edition",WS_OVERLAPPEDWINDOW|WS_CLIPCHILDREN,CW_USEDEFAULT,CW_USEDEFAULT,660,760,NULL,NULL,instance,NULL);if(!w)return 1;ShowWindow(w,show_command);UpdateWindow(w);MSG msg;BOOL message_result;while((message_result=GetMessageW(&msg,NULL,0,0))!=0){if(message_result==-1)return 2;TranslateMessage(&msg);DispatchMessageW(&msg);}return(int)msg.wParam;}

