[Русский](README.md) · [Setup](#windows-setup) · [Build](#build)

# RTSP Probe

**Development period** · June–July 2026

A Windows utility for checking whether an IP camera or video intercom panel is reachable and what video it delivers. The interface is in Russian and runs in a browser. A local Python server performs the checks.

**Who it helps** · Property management engineers, CCTV installers and support teams investigating missing video or intercom faults.

![Sample data showing H.264 stream details on the left and the intercom panel profile on the right](assets/overview.png)

## An intercom panel has no video. What next?

| Observation | Next check |
|---|---|
| No ping response | Select the panel profile (Панель) and check TCP. The device may filter ICMP. |
| TCP 554 is open but video is missing | Enter the full RTSP URL. Check the channel path, permissions and server response. |
| The stream opens but the player shows no video | Check codec support. Capture a frame with FFmpeg or play the stream in VLC. |
| Video drops intermittently | Run several samples, compare results and export the report for a ticket. |

The screenshot uses synthetic data. The URL `rtsp://192.0.2.10:554/stream1` illustrates the format. Substitute your device address and configured stream path.

## Profiles and limits

The panel profile checks TCP ports 80, 443, 554, 5060 and 8080. The SIP profile checks TCP ports 5060 and 5061. An open port does not confirm SIP registration, UDP connectivity or call setup.

Set a request path to check HTTP or HTTPS. **Маршрут/DNS** resolves the hostname and traces the route from this PC. **CMD** opens a separate Windows diagnostic console.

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
