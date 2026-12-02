# GSVmulti XYZ monitoring

Open the [XYZ session](gsvmulti-xyz.ucf) in GSVmulti 2.03 Pro. It uses COM11 for X, Y and Z in mg at 10 Hz. If Windows assigned a different data port, change all three ComNr entries and UserDevice.ComNo in a copy of the session.

1. Close the raw logger. In the shell on COM10, run mode gsvmulti.
2. Open the XYZ session in GSVmulti. With the data port open, run stream on in the shell.
3. In Recorder Yt, select Start Measuring. Use Start Recording to save a recording.
4. To return to full-rate capture, run stream off, close the GSVmulti data port, and run mode raw.

The UserDefined format uses 115200 baud, 8N1, a percent prefix, three semicolon-separated numeric values with a decimal point, and CRLF. Positions 1, 2 and 3 map to X, Y and Z. The firmware sends acceleration in mg. Set GSVmulti scaling to 1.

The 10 Hz stream shows snapshots for monitoring. Record with [the Windows logger](../../scripts/capture_xyz.py) for the full waveform.
