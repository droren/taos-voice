#!/bin/bash
# Build and install ~/Applications/Taos.app. Optional: SIGN_ID="certificate name" keeps the microphone permission between builds.
set -euo pipefail
cd "$(dirname "$0")/.."; R=$PWD; A=dist/Taos.app; rm -rf "$A"; mkdir -p "$A/Contents/MacOS" "$A/Contents/Resources"; cp app/Taos.icns "$A/Contents/Resources/"
swiftc -O -swift-version 5 app/main.swift -o "$A/Contents/MacOS/Taos" -framework Cocoa -framework WebKit -framework AVFoundation
cat > "$A/Contents/Info.plist" <<P
<?xml version="1.0" encoding="UTF-8"?><!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleIdentifier</key><string>${BUNDLE_ID:-local.taos-voice}</string><key>CFBundleName</key><string>Taos</string>
<key>CFBundleIconFile</key><string>Taos</string>
<key>CFBundleExecutable</key><string>Taos</string><key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>0.1</string><key>LSMinimumSystemVersion</key><string>14.0</string>
<key>NSHighResolutionCapable</key><true/><key>TaosRepo</key><string>$R</string>
<key>NSMicrophoneUsageDescription</key><string>Taos listens so that you can talk to him. Speech is processed on this Mac.</string>
<key>NSLocalNetworkUsageDescription</key><string>Taos reads the status of your home systems and can use a second Mac for longer jobs.</string>
<key>NSAppTransportSecurity</key><dict><key>NSAllowsLocalNetworking</key><true/></dict>
</dict></plist>
P
codesign --force --sign "${SIGN_ID:--}" "$A"; mkdir -p ~/Applications; rm -rf ~/Applications/Taos.app; cp -R "$A" ~/Applications/; echo "installed ~/Applications/Taos.app"
