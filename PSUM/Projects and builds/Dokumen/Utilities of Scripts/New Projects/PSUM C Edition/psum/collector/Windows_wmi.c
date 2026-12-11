#include "wmi.h"
#include <stdint.h>

typedef struct WindowsContext {
    PsumSnapshot *snapshot;
    int field;
    wchar_t instances[PSUM_MAX_BATTERIES][512];
} WindowsContext;

static BatteryData *target_for(WindowsContext *c, int id, const wchar_t *instance, bool create) {
    PsumSnapshot *s=c->snapshot;
    if (instance[0]) {
        for (size_t i=0;i<s->count;i++)
            if (lstrcmpiW(c->instances[i],instance)==0) return &s->batteries[i];
    } else if (id >= 0) {
        BatteryData *match=NULL;
        for (size_t i=0;i<s->count;i++) if (s->batteries[i].id==id) {
            if (match) return NULL; /* Tags may be shared by different devices. */
            match=&s->batteries[i];
        }
        if (match) return match;
    }
    if (!create || s->count >= PSUM_MAX_BATTERIES) return NULL;
    lstrcpynW(c->instances[s->count],instance,512);
    BatteryData *b=&s->batteries[s->count++]; battery_init(b); b->id=id; return b;
}

static void windows_row(IWbemClassObject *r, void *opaque) {
    WindowsContext *c=opaque; int id=-1;
    wmi_int(r,L"Tag",&id);
    if (id < 0) wmi_int(r,L"BatteryTag",&id);
    bool create = c->field==0 || c->field==5;
    wchar_t instance[512]={0};
    wmi_text(r,L"InstanceName",instance,512);
    BatteryData *b=target_for(c,id,instance,create);
    if (!b) return;
    if (b->id < 0) b->id=id;
    if (c->field==0) { /* BatteryStaticData */
        double n, capabilities;
        wchar_t windows_serial[PSUM_TEXT]={0};
        if (wmi_number(r,L"DesignedCapacity",&n)) b->design_wh=n/1000.0;
        if (wmi_number(r,L"DesignedVoltage",&n)) b->voltage_v=n/1000.0;
        wmi_text(r,L"ManufactureName",b->manufacturer,PSUM_TEXT);
        wchar_t raw_chemistry[PSUM_TEXT];
        if (wmi_text(r,L"Chemistry",raw_chemistry,PSUM_TEXT))
            chemistry_decode(raw_chemistry,false,b->chemistry,PSUM_TEXT);
        if (wmi_text(r,L"SerialNumber",windows_serial,PSUM_TEXT)) {
            lstrcpynW(b->windows_serial,windows_serial,PSUM_TEXT);
            if (b->lenovo_serial[0] && lstrcmpiW(b->lenovo_serial,windows_serial)!=0) {
                b->stale_lenovo_snapshot=true;
                b->lenovo_health[0]=0;
                b->cycle_count=-1;
            }
            lstrcpynW(b->serial,windows_serial,PSUM_TEXT);
        }
        if (wmi_number(r,L"Capabilities",&capabilities) && ((uint32_t)capabilities & 0x40000000u)) {
            b->relative_units=true; b->design_wh=-1;
        }
    } else if (c->field==1) {
        double n; if (!b->relative_units && (wmi_number(r,L"FullChargedCapacity",&n)||wmi_number(r,L"FullChargeCapacity",&n))) b->full_wh=n/1000.0;
    } else if (c->field==2) {
        double n, rate; bool charging=false, discharging=false;
        wmi_bool(r,L"Charging",&charging); wmi_bool(r,L"Discharging",&discharging);
        b->charging=charging; b->discharging=discharging;
        if (!b->relative_units && wmi_number(r,L"RemainingCapacity",&n)) b->remaining_wh=n/1000.0;
        if (wmi_number(r,L"Voltage",&n)) b->voltage_v=n/1000.0;
        if (!b->relative_units && wmi_number(r,L"Rate",&rate) && rate != 2147483648.0) {
            b->power_w=rate/1000.0;
            if (discharging && b->power_w>0) b->power_w=-b->power_w;
        }
        lstrcpyW(b->status,charging?L"Charging":discharging?L"Discharging":L"Idle");
    } else if (c->field==3) {
        if (wmi_int(r,L"CycleCount",&b->cycle_count)) b->cycle_from_windows=true;
    } else if (c->field==4) {
        double n; if (wmi_number(r,L"Temperature",&n)) b->temperature_c=n/10.0-273.15;
    } else if (c->field==5) { /* Win32_Battery */
        wmi_int(r,L"EstimatedChargeRemaining",&b->remaining_pct);
        wmi_text(r,L"Status",b->status,PSUM_TEXT);
        if (!b->manufacturer[0]) wmi_text(r,L"Name",b->manufacturer,PSUM_TEXT);
        if (!b->chemistry[0]) {
            wchar_t raw_chemistry[PSUM_TEXT];
            if (wmi_text(r,L"Chemistry",raw_chemistry,PSUM_TEXT))
                chemistry_decode(raw_chemistry,true,b->chemistry,PSUM_TEXT);
        }
    }
    if (b->stale_lenovo_snapshot) lstrcpyW(b->source,L"Windows WMI (stale Lenovo snapshot ignored)");
    else if (!b->source[0] || wcscmp(b->source,L"Unavailable")==0) lstrcpyW(b->source,L"Windows WMI");
    else if (wcsstr(b->source,L"Windows")==NULL) lstrcpyW(b->source,L"Lenovo WMI + Windows WMI");
}

bool collect_windows(PsumSnapshot *s) {
    bool any=false; WindowsContext c={s,0};
    /* Static rows provide stable pack tags. If Lenovo already supplied multiple packs,
       unmatched rows are not assigned by enumeration order. */
    any |= wmi_query(L"ROOT\\WMI",L"BatteryStaticData",windows_row,&c);
    c.field=1; any |= wmi_query(L"ROOT\\WMI",L"BatteryFullChargedCapacity",windows_row,&c);
    c.field=2; any |= wmi_query(L"ROOT\\WMI",L"BatteryStatus",windows_row,&c);
    c.field=3; any |= wmi_query(L"ROOT\\WMI",L"BatteryCycleCount",windows_row,&c);
    c.field=4; any |= wmi_query(L"ROOT\\WMI",L"BatteryTemperature",windows_row,&c);
    /* Win32_Battery has no shared pack key. Only supplement an unambiguous
       single-pack result; never assign its rows by enumeration order. */
    PsumSnapshot fallback={0};
    WindowsContext basic={0}; basic.snapshot=&fallback; basic.field=5;
    any |= wmi_query(L"ROOT\\CIMV2",L"Win32_Battery",windows_row,&basic);
    if (!s->count) {
        s->count=fallback.count;
        CopyMemory(s->batteries,fallback.batteries,sizeof(s->batteries));
    } else if (s->count==1 && fallback.count==1) {
        s->batteries[0].remaining_pct=fallback.batteries[0].remaining_pct;
        if (!s->batteries[0].manufacturer[0])
            lstrcpynW(s->batteries[0].manufacturer,fallback.batteries[0].manufacturer,PSUM_TEXT);
        if (!s->batteries[0].chemistry[0])
            lstrcpynW(s->batteries[0].chemistry,fallback.batteries[0].chemistry,PSUM_TEXT);
    }
    s->windows_available=any;
    return any;
}
