#define COBJMACROS
#include "wmi.h"
#include <oleauto.h>
#include <wchar.h>
#include <wctype.h>
#include <limits.h>
#include <math.h>

static bool formatted_number(const VARIANT *value, double *out) {
    VARIANT text;
    VariantInit(&text);
    if (FAILED(VariantChangeType(&text,(VARIANT *)value,0,VT_BSTR))) return false;
    const wchar_t *source=text.bstrVal;
    if (!source) {VariantClear(&text);return false;}
    const wchar_t *colon=wcsrchr(source,L':');
    if (iswalpha(*source) && colon) source=colon+1;
    while (*source && !iswdigit(*source) && *source!=L'+' && *source!=L'-') source++;
    if (!*source) {VariantClear(&text);return false;}
    wchar_t number[96]; size_t used=0;
    while (*source && used+1<sizeof(number)/sizeof(number[0])) {
        if (iswdigit(*source) || *source==L'+' || *source==L'-' || *source==L'.' || *source==L',')
            number[used++]=*source++;
        else break;
    }
    number[used]=0;
    wchar_t *dot=wcsrchr(number,L'.'), *comma=wcsrchr(number,L',');
    if (dot && comma) {
        wchar_t decimal=dot>comma?L'.':L',';
        size_t write=0;
        for(size_t read=0;number[read];read++) {
            if ((number[read]==L'.'||number[read]==L',') && number[read]!=decimal) continue;
            number[write++]=number[read]==decimal?L'.':number[read];
        }
        number[write]=0;
    } else if (comma) {
        *comma=L'.';
    }
    wchar_t *end=NULL;
    double parsed=wcstod(number,&end);
    bool ok=end && end!=number;
    if (ok) *out=parsed;
    VariantClear(&text);
    return ok;
}

static bool variant_number(const VARIANT *v, double *out) {
    VARIANT n;
    VariantInit(&n);
    if (SUCCEEDED(VariantChangeType(&n, (VARIANT *)v, 0, VT_R8))) {
        *out = n.dblVal;
        VariantClear(&n);
        return true;
    }
    return false;
}

bool wmi_number(IWbemClassObject *row, const wchar_t *name, double *value) {
    VARIANT v;
    VariantInit(&v);
    HRESULT hr = IWbemClassObject_Get(row, name, 0, &v, NULL, NULL);
    bool ok = SUCCEEDED(hr) && v.vt != VT_NULL && v.vt != VT_EMPTY &&
              (variant_number(&v, value) || formatted_number(&v, value));
    VariantClear(&v);
    return ok;
}

bool wmi_int(IWbemClassObject *row, const wchar_t *name, int *value) {
    double n;
    if (!wmi_number(row, name, &n) || !isfinite(n) || n<INT_MIN || n>INT_MAX) return false;
    *value = (int)n;
    return true;
}

bool wmi_bool(IWbemClassObject *row, const wchar_t *name, bool *value) {
    VARIANT v, n;
    VariantInit(&v); VariantInit(&n);
    HRESULT hr = IWbemClassObject_Get(row, name, 0, &v, NULL, NULL);
    if (FAILED(hr) || v.vt == VT_NULL || v.vt == VT_EMPTY ||
        FAILED(VariantChangeType(&n, &v, 0, VT_BOOL))) {
        VariantClear(&v); VariantClear(&n); return false;
    }
    *value = n.boolVal == VARIANT_TRUE;
    VariantClear(&v); VariantClear(&n); return true;
}

bool wmi_text(IWbemClassObject *row, const wchar_t *name, wchar_t *value, size_t capacity) {
    VARIANT v, s;
    VariantInit(&v); VariantInit(&s);
    HRESULT hr = IWbemClassObject_Get(row, name, 0, &v, NULL, NULL);
    if (FAILED(hr) || v.vt == VT_NULL || v.vt == VT_EMPTY ||
        FAILED(VariantChangeType(&s, &v, 0, VT_BSTR))) {
        VariantClear(&v); VariantClear(&s); return false;
    }
    lstrcpynW(value, s.bstrVal, (int)capacity);
    VariantClear(&v); VariantClear(&s); return true;
}

static bool wmi_read_rows(IEnumWbemClassObject *rows,WmiRowHandler handler,void *context) {
    bool any=false; HRESULT hr;
    ULONGLONG started=GetTickCount64();
    for (;;) {
        IWbemClassObject *row = NULL;
        ULONG returned = 0;
        hr = IEnumWbemClassObject_Next(rows, 3000, 1, &row, &returned);
        if (FAILED(hr)) {if (row) IWbemClassObject_Release(row);break;}
        if (returned && row) {
            any = true;
            handler(row, context);
            IWbemClassObject_Release(row);
        }
        if (hr==WBEM_S_FALSE) break;
        /* A timeout is not EOF. Allow a slow provider to finish, but bound
           enumeration so a permanently stalled provider cannot pin refresh. */
        if (GetTickCount64()-started>=30000) break;
        if (!returned && hr!=WBEM_S_TIMEDOUT) break;
    }
    return any;
}

bool wmi_query(const wchar_t *name_space, const wchar_t *class_name,
               WmiRowHandler handler, void *context) {
    IWbemLocator *locator = NULL;
    IWbemServices *services = NULL;
    IEnumWbemClassObject *rows = NULL;
    BSTR ns = NULL, language = NULL, query = NULL;
    wchar_t query_text[256];
    bool any = false;
    HRESULT hr = CoCreateInstance(&CLSID_WbemLocator, NULL, CLSCTX_INPROC_SERVER,
                                  &IID_IWbemLocator, (void **)&locator);
    if (FAILED(hr)) goto done;
    ns = SysAllocString(name_space);
    if (!ns) goto done;
    hr = IWbemLocator_ConnectServer(locator, ns, NULL, NULL, NULL, 0, NULL, NULL, &services);
    if (FAILED(hr)) goto done;
    hr = CoSetProxyBlanket((IUnknown *)services, RPC_C_AUTHN_WINNT, RPC_C_AUTHZ_NONE,
                           NULL, RPC_C_AUTHN_LEVEL_CALL, RPC_C_IMP_LEVEL_IMPERSONATE,
                           NULL, EOAC_NONE);
    if (FAILED(hr)) goto done;
    /* Probe optional classes as the Python collector does. */
    BSTR class_path=SysAllocString(class_name);
    IWbemClassObject *definition=NULL;
    if (!class_path) goto done;
    hr=IWbemServices_GetObject(services,class_path,0,NULL,&definition,NULL);
    SysFreeString(class_path);
    if (definition) IWbemClassObject_Release(definition);
    if (FAILED(hr)) goto done;
    if (swprintf_s(query_text,256,L"SELECT * FROM %s",class_name)<0) goto done;
    language = SysAllocString(L"WQL");
    query = SysAllocString(query_text);
    if (!language || !query) goto done;
    hr = IWbemServices_ExecQuery(services, language, query,
                                 WBEM_FLAG_FORWARD_ONLY | WBEM_FLAG_RETURN_IMMEDIATELY,
                                 NULL, &rows);
    if (FAILED(hr)) goto done;
    any=wmi_read_rows(rows,handler,context);
done:
    if (rows) IEnumWbemClassObject_Release(rows);
    if (services) IWbemServices_Release(services);
    if (locator) IWbemLocator_Release(locator);
    if (query) SysFreeString(query);
    if (language) SysFreeString(language);
    if (ns) SysFreeString(ns);
    return any;
}

