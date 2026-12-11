#include <stdio.h>
#include "../psum/collector/wmi.c"
#include "../psum/models/battery.c"
#include "../psum/models/chemistry.c"
#include "../psum/analysis/health.c"
#include "../psum/automation/collect.c"

bool collect_windows(PsumSnapshot *s) {(void)s;return false;}
bool collect_lenovo(PsumSnapshot *s) {(void)s;return false;}
static int failures, calls, delivered, releases;
static void check(bool ok,const char *name) {
    printf("%s: %s\n",ok?"PASS":"FAIL",name);
    if (!ok) failures++;
}
static ULONG STDMETHODCALLTYPE release_row(IWbemClassObject *row) {
    (void)row;releases++;return 1;
}
static IWbemClassObjectVtbl row_methods={.Release=release_row};
static IWbemClassObject fake_row={&row_methods};
static HRESULT STDMETHODCALLTYPE next_row(IEnumWbemClassObject *rows,LONG timeout,ULONG count,
                                          IWbemClassObject **row,ULONG *returned) {
    (void)rows;(void)timeout;(void)count;
    calls++;
    if (calls==1) return WBEM_S_TIMEDOUT;
    if (calls==2) {*row=&fake_row;*returned=1;return WBEM_S_NO_ERROR;}
    return WBEM_S_FALSE;
}
static void receive(IWbemClassObject *row,void *ctx) {(void)row;(void)ctx;delivered++;}
int main(void) {
    wchar_t chemistry[PSUM_TEXT],fourcc_number[32];
    check(chemistry_decode(L"6",true,chemistry,PSUM_TEXT) &&
          !wcscmp(chemistry,L"Lithium-ion"),"CIM chemistry enum is decoded");
    unsigned long lion=(unsigned long)L'L'|((unsigned long)L'I'<<8)|
        ((unsigned long)L'O'<<16)|((unsigned long)L'N'<<24);
    swprintf_s(fourcc_number,32,L"%lu",lion);
    check(chemistry_decode(fourcc_number,false,chemistry,PSUM_TEXT) &&
          !wcscmp(chemistry,L"Lithium-ion"),"numeric four-character chemistry is decoded");
    check(chemistry_decode(L"NiZn",false,chemistry,PSUM_TEXT) &&
          !wcscmp(chemistry,L"Nickel-zinc"),"documented chemistry abbreviation is decoded");
    check(chemistry_decode(L"Na-Ion",false,chemistry,PSUM_TEXT) &&
          !wcscmp(chemistry,L"Na-Ion"),"future chemistry text is preserved");
    check(chemistry_decode(L"42",true,chemistry,PSUM_TEXT) &&
          !wcscmp(chemistry,L"42"),"future CIM chemistry value is preserved");
    BatteryData health_battery;
    battery_init(&health_battery);
    health_battery.design_wh=50;health_battery.full_wh=40;health_battery.remaining_wh=20;
    health_battery.remaining_pct=50;
    BatteryHealth health=analyze_health(&health_battery);
    check(health.capacity_known && health.fill_known && health.capacity_pct==80 &&
          health.energy_fill_pct==50 && !wcscmp(health.classification,L"GOOD"),
          "finite battery telemetry produces health and fill metrics");
    health_battery.full_wh=NAN;
    health=analyze_health(&health_battery);
    check(!health.capacity_known && !health.fill_known && !wcscmp(health.classification,L"N/A"),
          "non-finite telemetry is rejected");
    health=analyze_health(NULL);
    check(!health.capacity_known && !wcscmp(health.classification,L"N/A"),
          "null battery input is safe");
    IEnumWbemClassObjectVtbl methods={.Next=next_row};
    IEnumWbemClassObject rows={&methods};
    check(wmi_read_rows(&rows,receive,NULL) && calls==3 && delivered==1 && releases==1,
          "timeout retries until delayed row and EOF; row released");
    VARIANT v;VariantInit(&v);v.vt=VT_BSTR;
    v.bstrVal=SysAllocString(L"Battery 0: 305");
    double number=0;
    check(formatted_number(&v,&number) && number==305,"odometer uses count instead of pack index");
    VariantClear(&v);
    v.vt=VT_BSTR;v.bstrVal=SysAllocString(L"39,96Wh");
    check(formatted_number(&v,&number) && fabs(number-39.96)<0.001,"Lenovo decimal capacity parsing");
    VariantClear(&v);
    PsumSnapshot live={0},cached={0};
    live.count=cached.count=1;cached.lenovo_available=true;
    battery_init(&live.batteries[0]);battery_init(&cached.batteries[0]);
    lstrcpyW(live.batteries[0].windows_serial,L"current");
    lstrcpyW(cached.batteries[0].serial,L"old");
    live.batteries[0].full_wh=40;cached.batteries[0].full_wh=90;
    cached.batteries[0].cycle_count=500;
    supplement_lenovo(&live,&cached);
    check(live.batteries[0].stale_lenovo_snapshot && live.batteries[0].cycle_count==-1 &&
          live.batteries[0].full_wh==40,"replacement excludes stale cycles and capacity");
    live.batteries[0].stale_lenovo_snapshot=false;
    lstrcpyW(cached.batteries[0].serial,L"current");
    supplement_lenovo(&live,&cached);
    check(live.batteries[0].cycle_count==500 && live.batteries[0].full_wh==40,
          "matching Lenovo supplies cycles but preserves live capacity");
    live.batteries[0].cycle_count=12;live.batteries[0].cycle_from_windows=true;
    supplement_lenovo(&live,&cached);
    check(live.batteries[0].cycle_count==12,"Windows cycle count takes priority");
    live.batteries[0].cycle_count=-1;
    cached.count=2;cached.batteries[1]=cached.batteries[0];
    supplement_lenovo(&live,&cached);
    check(live.batteries[0].cycle_count==-1,"duplicate serials are not merged");
    cached.count=1;cached.batteries[0].serial[0]=0;
    lstrcpyW(cached.batteries[0].fru,L"test-fru");
    lstrcpyW(cached.batteries[0].lenovo_health,L"Green");
    lstrcpyW(cached.batteries[0].chemistry,L"Li-Ion");
    lstrcpyW(cached.batteries[0].firmware,L"1.0");
    lstrcpyW(cached.batteries[0].barcode,L"test-barcode");
    cached.batteries[0].temperature_c=25;
    supplement_lenovo(&live,&cached);
    check(!wcscmp(live.batteries[0].cached_lenovo_fru,L"test-fru") &&
          !live.batteries[0].fru[0] && live.batteries[0].cycle_count==500,
          "single pack without serial restores Lenovo cycles and labeled cached FRU");
    check(!wcscmp(live.batteries[0].lenovo_health,L"Green") &&
          !wcscmp(live.batteries[0].chemistry,L"Li-Ion") &&
          !wcscmp(live.batteries[0].firmware,L"1.0") &&
          !wcscmp(live.batteries[0].barcode,L"test-barcode") && live.batteries[0].temperature_c==25 &&
          live.batteries[0].full_wh==40,"Lenovo detail fields restored without replacing live capacity");
    cached.count=2;
    PsumSnapshot ambiguous={0};ambiguous.count=1;battery_init(&ambiguous.batteries[0]);
    supplement_lenovo(&ambiguous,&cached);
    check(!ambiguous.batteries[0].lenovo_health[0] && !ambiguous.batteries[0].firmware[0],
          "multiple cached packs without matching serials remain separate");
    ZeroMemory(&live,sizeof(live));supplement_lenovo(&live,&cached);
    check(live.count==2 && live.batteries[0].cycle_count==500,"Lenovo-only fallback remains available");
    return failures?1:0;
}
