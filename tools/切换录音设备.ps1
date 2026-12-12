param([ValidateSet('virtual','real')][string]$Target = 'virtual')

Add-Type @"
using System;
using System.Runtime.InteropServices;

[ComImport, Guid("870af99c-171d-4f9e-af0d-e63df40c2bc9")]
public class PolicyConfigClient { }

[ComImport, Guid("f8679f50-850a-41cf-9c72-430f290290c8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface IPolicyConfig {
    void GetMixFormat(IntPtr p, IntPtr f);
    void GetDeviceFormat(IntPtr p, int b, IntPtr f);
    void ResetDeviceFormat(IntPtr p);
    void SetDeviceFormat(IntPtr p, IntPtr e, IntPtr m);
    void GetProcessingPeriod(IntPtr p, int b, IntPtr a, IntPtr c);
    void SetProcessingPeriod(IntPtr p, IntPtr v);
    void GetShareMode(IntPtr p, IntPtr m);
    void SetShareMode(IntPtr p, IntPtr m);
    void GetPropertyValue(IntPtr p, int b, IntPtr k, IntPtr v);
    void SetPropertyValue(IntPtr p, int b, IntPtr k, IntPtr v);
    int SetDefaultEndpoint([MarshalAs(UnmanagedType.LPWStr)] string id, int role);
    void SetEndpointVisibility(IntPtr p, int b);
}

public static class AudioDefault {
    public static int Set(string deviceId) {
        var cfg = (IPolicyConfig)new PolicyConfigClient();
        int rc = 0;
        for (int role = 0; role <= 2; role++) rc = cfg.SetDefaultEndpoint(deviceId, role);
        return rc;
    }
}
"@

$ids = @{
  virtual = '{0.0.1.00000000}.{F77D128B-CC42-4C8E-A4EF-3DE7C1933442}'   # CABLE Output (VB-Audio Virtual Cable)
  real    = '{0.0.1.00000000}.{46D75A19-7726-40BC-8D47-666598877BB1}'   # 麦克风 (Realtek(R) Audio)
}

$rc = [AudioDefault]::Set($ids[$Target])
if ($rc -eq 0) { "已切换默认录音设备 → $Target" } else { "切换失败，hr=$rc" }
