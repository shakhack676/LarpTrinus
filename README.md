# Larp Trinus

Larp Trinus is an independent, experimental desktop streaming server for use with Trinus Cardboard. The Linux edition provides a graphical interface for starting a local session, configuring video and mapping phone orientation to relative mouse movement. A native Windows port is also available as source.

This project is not affiliated with or endorsed by Trinus VR. Compatibility with the official Android app depends on its version and the available protocol behavior. No paid features or licensing checks are bypassed.

## Project layout

- [Linux 3.25 server](versao-3.25-servidor/) — [setup, controls and troubleshooting](versao-3.25-servidor/README.md).
- [Windows 3.25](windows-3.25/) — [build and usage](windows-3.25/README.md) and [CI instructions](windows-3.25/README-CI.md).
- [Windows build workflow](.github/workflows/windows.yml) — builds and tests on GitHub-hosted Windows runners.

## Features

- Graphical session controls, network discovery and local connection settings.
- Desktop capture and streaming with configurable resolution, frame rate and quality. Monoscopic output sends one desktop image; stereo conversion is experimental.
- Orientation-based relative mouse input, calibration, smoothing, axis inversion and stop controls.
- Low-latency, Game and Lite video profiles where supported by the platform.
- Experimental OpenVR driver support. SteamVR integration and official Android client interoperability require further real-device testing.

## Linux setup and use

For a packaged build, obtain a trusted AppImage and verify its SHA-256 checksum against the value supplied by its distributor. No AppImage is included in this repository. On x86-64 Linux, make the AppImage executable in your file manager or run:

~~~sh
chmod +x Larp-Trinus-v3.25-x86_64.AppImage
./Larp-Trinus-v3.25-x86_64.AppImage
~~~

To run from source, see the [Linux setup guide](versao-3.25-servidor/README.md) for Python/Tk, FFmpeg, capture backend and input permissions. Wayland capture may require a desktop portal and PipeWire. Mouse output requires access to `/dev/uinput`; review the supplied rules before changing system permissions.

1. Connect the PC and phone to the same trusted local network. Ethernet for the PC and 5 GHz Wi-Fi for the phone can help.
2. Install and open [Trinus Cardboard](https://trinusvr.com/files/trinusCardboard.apk) on Android if it is compatible with your device.
3. Open Larp Trinus and select **Iniciar servidor**. Start the connection in Trinus Cardboard. Check the session status in the desktop interface.
4. Choose video settings and enable tracking only when needed. Use the stop controls to end mouse input and the server session.

See the Linux guide for capture sources, stereo settings and troubleshooting. The local stream is not intended for exposure to the public internet.

## Windows build

The Windows port is experimental. A verified Windows executable is not included in the source tree.

For a local build, install 64-bit Python with Tk and PowerShell 7, then follow the [CI build instructions](windows-3.25/README-CI.md). The optional OpenVR driver also requires CMake and Visual Studio C++ tools.

To build on GitHub, open [Actions](https://github.com/shakhack676/LarpTrinus/actions/workflows/windows.yml), select **Build Larp Trinus Windows**, and choose **Run workflow**. Optionally enable OpenVR. After a successful run, download the `Larp-Trinus-Windows-3.25` artifact from the run page. GitHub artifacts expire after the configured retention period. The workflow requires permission to run Actions and does not publish a release.

## Experimental limits

- The official Trinus Cardboard protocol is proprietary. Compatibility is based on observed behavior and is not guaranteed across client versions.
- Capture support depends on the desktop session, GPU, permissions and available backends. Direct SteamVR compositor capture and full runtime compatibility have not been validated.
- MJPEG quality affects bandwidth dynamically. Lower resolution or frame rate can reduce load at the cost of detail or smoothness.
- Orientation tracking does not provide full positional 6DoF. Physical phone, lens alignment, latency and Windows input/capture need testing on real hardware.
- Automated tests cannot establish headset comfort, real network latency or complete game compatibility.

## License and third-party notices

Project code is distributed under the [MIT license](LICENSE). Third-party components retain their own licenses. Review the [Linux transport notice](versao-3.25-servidor/linux/TRINUS-TRANSPORT-LICENSE.txt), [Windows transport notice](windows-3.25/TRANSPORT-LICENSE.txt), [OpenVR license](windows-3.25/openvr/OPENVR-LICENSE.txt) and [FFmpeg notices](windows-3.25/tools/FFmpeg-NOTICES.txt). FFmpeg and bundled libraries may impose separate redistribution obligations. Consult [FFmpeg legal guidance](https://ffmpeg.org/legal.html) and verify the exact build and corresponding sources before redistributing binaries.
