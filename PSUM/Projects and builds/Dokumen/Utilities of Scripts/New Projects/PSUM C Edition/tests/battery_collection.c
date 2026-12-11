/* Deterministic provider fixtures: no live WMI or history writes. */
#include <stdio.h>
#include "../psum/collector/Windows_wmi.c"
#include "../psum/models/battery.c"
#include "../psum/models/chemistry.c"

typedef struct Fixture { const wchar_t *instance; int tag; double capacity; int pct; } Fixture;
static int mode, failures;
static void check(bool ok,const char *name) {
    printf("%s: %s\n",ok?"PASS":"FAIL",name);
    if (!ok) failures++;
}
bool wmi_int(IWbemClassObject *row,const wchar_t *name,int *out) {
    Fixture *f=(Fixture *)row;
    if (!wcscmp(name,L"Tag") && f->tag>=0) {*out=f->tag;return true;}
    if (!wcscmp(name,L"EstimatedChargeRemaining") && f->pct>=0) {*out=f->pct;return true;}
    return false;
}
bool wmi_number(IWbemClassObject *row,const wchar_t *name,double *out) {
    if (!wcscmp(name,L"DesignedCapacity") || !wcscmp(name,L"FullChargedCapacity")) {
        *out=((Fixture *)row)->capacity;return true;
    }
    return false;
}
bool wmi_text(IWbemClassObject *row,const wchar_t *name,wchar_t *out,size_t cap) {
    Fixture *f=(Fixture *)row;
    if (!wcscmp(name,L"InstanceName") && f->instance) {lstrcpynW(out,f->instance,(int)cap);return true;}
    return false;
}
bool wmi_bool(IWbemClassObject *row,const wchar_t *name,bool *out) {
    (void)row;(void)name;(void)out;return false;
}
bool wmi_query(const wchar_t *ns,const wchar_t *name,WmiRowHandler handler,void *ctx) {
    (void)ns;
    Fixture a={L"pack-a",7,50000,-1}, b={L"pack-b",7,80000,-1};
    if (!wcscmp(name,L"Win32_Battery")) {
        Fixture x={NULL,-1,0,20}, y={NULL,-1,0,90};
        handler((IWbemClassObject *)&x,ctx);
        if (mode!=1) handler((IWbemClassObject *)&y,ctx);
        return true;
    }
    if (mode==2) return false;
    if (!wcscmp(name,L"BatteryStaticData")) {
        handler((IWbemClassObject *)&a,ctx);
        if (mode!=1) handler((IWbemClassObject *)&b,ctx);
        return true;
    }
    if (!wcscmp(name,L"BatteryFullChargedCapacity")) {
        a.capacity=40000;b.capacity=60000;
        if (mode!=1) handler((IWbemClassObject *)&b,ctx); /* reversed order */
        handler((IWbemClassObject *)&a,ctx);
        Fixture unrelated={L"unknown-pack",7,999000,-1};
        handler((IWbemClassObject *)&unrelated,ctx);
        return true;
    }
    return false;
}
int main(void) {
    PsumSnapshot s={0};collect_windows(&s);
    check(s.count==2,"two packs with identical tags remain separate");
    check(s.batteries[0].design_wh==50 && s.batteries[1].design_wh==80,"static capacities retain pack identity");
    check(s.batteries[0].full_wh==40 && s.batteries[1].full_wh==60,"reordered capacity rows match by instance");
    check(s.batteries[0].remaining_pct==-1 && s.batteries[1].remaining_pct==-1,"ambiguous Win32 rows do not contaminate packs");
    mode=1;ZeroMemory(&s,sizeof(s));collect_windows(&s);
    check(s.count==1 && s.batteries[0].full_wh==40,"unmatched row cannot overwrite the only pack");
    check(s.batteries[0].remaining_pct==20,"single-pack Win32 supplementation retained");
    mode=2;ZeroMemory(&s,sizeof(s));collect_windows(&s);
    check(s.count==2 && s.batteries[0].remaining_pct==20 && s.batteries[1].remaining_pct==90,"Win32-only fallback retains both packs");
    return failures?1:0;
}
