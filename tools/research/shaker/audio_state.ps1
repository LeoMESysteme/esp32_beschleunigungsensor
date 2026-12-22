# Prints the active audio outputs as JSON: name, id, default, level in dB, mute, mix format. Changes nothing.
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices; using System.Collections.Generic;
[ComImport,Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class Enumerator{}
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IEnumerator{int EnumAudioEndpoints(int flow,int state,out ICollection c);int GetDefaultAudioEndpoint(int flow,int role,out IDevice d);}
[Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface ICollection{int GetCount(out int n);int Item(int i,out IDevice d);}
[Guid("D666063F-1587-4E43-81F1-B948E807363F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IDevice{int Activate(ref Guid g,int c,IntPtr p,[MarshalAs(UnmanagedType.IUnknown)] out object o);int OpenPropertyStore(int a,out IStore s);int GetId([MarshalAs(UnmanagedType.LPWStr)] out string s);}
[StructLayout(LayoutKind.Sequential)] public struct Key{public Guid g;public int p;}
[StructLayout(LayoutKind.Sequential)] public struct Variant{public short t;short a,b,c;public IntPtr v;public IntPtr w;}
[Guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IStore{int GetCount(out int n);int GetAt(int i,out Key k);int GetValue(ref Key k,out Variant v);}
[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)] interface IVolume{int a();int b();int c();int d(float f,ref Guid g);int e(float f,ref Guid g);int GetDb(out float f);int GetScalar(out float f);int f1();int f2();int f3();int f4();int f5();int GetMute(out bool m);}
public class Output{public string name,id;public bool is_default,mute;public double level_db,level;public int channels,rate_hz,bits;}
public static class Audio{public static List<Output> Read(){var all=new List<Output>();var e=(IEnumerator)(object)new Enumerator();IDevice d;string standard="";if(e.GetDefaultAudioEndpoint(0,0,out d)==0)d.GetId(out standard);
ICollection c;e.EnumAudioEndpoints(0,1,out c);int n;c.GetCount(out n);for(int i=0;i<n;i++){var o=new Output();c.Item(i,out d);d.GetId(out o.id);o.is_default=o.id==standard;IStore s;d.OpenPropertyStore(0,out s);
var k=new Key{g=new Guid("a45c254e-df1c-4efd-8020-67d146a850e0"),p=14};Variant v;s.GetValue(ref k,out v);o.name=Marshal.PtrToStringUni(v.v);
k=new Key{g=new Guid("f19f064d-082c-4e27-bc73-6882a1bb8e4c"),p=0};s.GetValue(ref k,out v);if(v.w!=IntPtr.Zero){o.channels=Marshal.ReadInt16(v.w,2);o.rate_hz=Marshal.ReadInt32(v.w,4);o.bits=Marshal.ReadInt16(v.w,14);}
var g=typeof(IVolume).GUID;object x;d.Activate(ref g,23,IntPtr.Zero,out x);float f;((IVolume)x).GetDb(out f);o.level_db=Math.Round(f,2);((IVolume)x).GetScalar(out f);o.level=Math.Round(f,4);((IVolume)x).GetMute(out o.mute);all.Add(o);}return all;}}
'@
[Console]::OutputEncoding = [Text.Encoding]::UTF8
ConvertTo-Json -InputObject @([Audio]::Read()) -Compress
