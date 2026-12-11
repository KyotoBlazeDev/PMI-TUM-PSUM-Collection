Imports System.Runtime.InteropServices
Imports System.Diagnostics
Imports System.Threading.Tasks

Friend Module PowerService
    <StructLayout(LayoutKind.Sequential)>
    Friend Structure PowerSnapshot
        Public AC As Byte
        Public Flags As Byte
        Public Percent As Byte
        Public Saver As Byte
        Public Remaining As UInteger
        Public FullTime As UInteger
    End Structure

    <DllImport("kernel32.dll", SetLastError:=True)>
    Private Function GetSystemPowerStatus(ByRef status As PowerSnapshot) As Boolean
    End Function

    Friend Function ReadStatus() As PowerSnapshot
        Dim status As New PowerSnapshot
        If Not GetSystemPowerStatus(status) Then Throw New ComponentModel.Win32Exception(Marshal.GetLastWin32Error())
        Return status
    End Function

    Friend Function State(status As PowerSnapshot) As String
        If status.Flags = 255 Then Return "Unknown"
        If (status.Flags And 128) <> 0 Then Return "No battery"
        Dim parts As New List(Of String)
        If (status.Flags And 8) <> 0 Then parts.Add("Charging")
        If (status.Flags And 4) <> 0 Then
            parts.Add("Critical")
        ElseIf (status.Flags And 2) <> 0 Then
            parts.Add("Low")
        End If
        If parts.Count = 0 Then parts.Add(If(status.AC = 0, "Discharging", If(status.AC = 1, "On AC power", "Unknown")))
        Return String.Join(" · ", parts)
    End Function

    Friend Async Function RunPowercfgAsync(ParamArray arguments As String()) As Task(Of String)
        Dim info As New ProcessStartInfo(IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "powercfg.exe")) With {
            .UseShellExecute = False, .CreateNoWindow = True, .RedirectStandardOutput = True, .RedirectStandardError = True}
        For Each argument In arguments
            info.ArgumentList.Add(argument)
        Next
        Using process As New Process With {.StartInfo = info}
            process.Start()
            Dim output = process.StandardOutput.ReadToEndAsync()
            Dim errors = process.StandardError.ReadToEndAsync()
            Using timeout As New Threading.CancellationTokenSource(TimeSpan.FromSeconds(30))
                Try
                    Await process.WaitForExitAsync(timeout.Token)
                Catch ex As OperationCanceledException
                    process.Kill(True)
                    Throw New TimeoutException("Windows took too long to return power information.")
                End Try
            End Using
            Dim result = Await output
            Dim errorText = Await errors
            If process.ExitCode <> 0 Then Throw New InvalidOperationException(If(String.IsNullOrWhiteSpace(errorText), result, errorText).Trim())
            Return result.Trim()
        End Using
    End Function
End Module
