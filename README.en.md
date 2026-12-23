[Русский](README.md) · [Setup](#windows-setup) · [Build](#build)

# RTSP Probe

A local Windows diagnostic tool for property management teams maintaining IP cameras and video intercom panels. It helps engineers investigate missing video and attach useful findings to a service ticket.

![RTSP Probe with the stream controls on the left and the intercom panel profile on the right](assets/overview.png)

The interface is in Russian. A Python server on the same computer runs the checks. The computer needs network access to the equipment.

## When an intercom panel has no video

1. Add the device address on the right and select the panel profile (Панель). If ping fails, check whether TCP port 554 responds.
2. Add a full stream URL on the left and select Проверить RTSP. The example `rtsp://192.0.2.10:554/stream1` illustrates the format. Use the address and path configured on your device.
3. Review the codec, resolution, frame rate, bitrate and audio. Use Кадр to capture a single frame via FFmpeg or VLC to view the stream.
4. For intermittent issues, run multiple samples and compare the results. Copy the report or export it as a text file.

| Check | Interpretation |
|---|---|
| RTSP | A successful TCP connection alone does not establish that the channel delivers video. |
| Intercom panel | Tests TCP ports 80, 443, 554, 5060 and 8080. Custom ports are supported. |
| SIP | Checks TCP connectivity on 5060 and 5061. UDP, registration and call setup require separate checks. |
| HTTP / HTTPS | Returns the response code for the selected path on recognized web ports. |
| Route / DNS | Resolves the hostname and traces the route from this PC. CMD opens a separate Windows diagnostic console. |

## Windows setup

1. Extract the source archive. Run `CHECK_REQUIREMENTS.bat` to check for Python, FFmpeg with ffprobe, and VLC.
2. Install missing dependencies manually or run `INSTALL_WINDOWS.bat`. The script uses WinGet and automatically accepts package agreements. VLC is only needed for external playback.
3. Launch `RTSP_Probe.bat` to open `http://127.0.0.1:8765`. Use `RTSP_Probe.vbs` to start without a console window.

With Python 3.12 installed, you can also run `python server.py --open`. The server uses the Python standard library. Press Ctrl+C in the console or run `stop_rtsp_probe.bat` to stop it.

## Data handling

Only check devices you are authorized to manage. The local process and selected media tools receive the full URL. Cards and reports retain only the scheme, host and port from RTSP URLs. Review addresses, hostnames, routes and captured images before sharing.

## Build

`BUILD_SETUP.bat` runs the [IExpress build script](tools/build_setup.ps1) and writes `dist/RTSP_Probe_Setup.exe`. The builder includes local `python`, `runtime` and `bin` directories when present. Inspect them before distributing a build.

Run `python -m unittest discover -s tests` for tests with synthetic data. No camera is required.
