# BLE Heart Rate for Home Assistant

A Home Assistant custom integration for standard Bluetooth LE Heart Rate
Profile (HRP) broadcasters. It connects to the device over BLE, subscribes to
Heart Rate Measurement notifications (0x2A37), and reports live heart rate.

Built for a Google Pixel Watch 2 broadcasting via Wear OS "Connected Fitness",
but it works with any device that exposes the standard Heart Rate service
(0x180D) — chest straps, armbands, and other watches included.

## Entities

- **Heart Rate** — live heart rate in bpm (goes unknown a few seconds after
  the broadcast stops)
- **Battery** — device battery level, if the device exposes the standard
  Battery Service while broadcasting
- **Connected** — binary sensor that is on while Home Assistant is connected
  to the broadcast

## Setup

Install via the Home Assistant Marketplace (HACS) as a custom repository and
restart Home Assistant.

**Pixel Watch 2 (Wear OS 6):**
1. Swipe down from the watch face → **Connected Fitness**.
2. Under **Allow more devices**, turn on **Extended pairing** (this lets
   equipment without a screen, like Home Assistant, connect).
3. Tap **Connect** to start broadcasting before each workout.

Home Assistant will offer the discovered watch automatically; confirm to add
it. Manual setup by Bluetooth MAC address is also available under
**Add Integration → BLE Heart Rate**.

Note: Bluetooth LE allows only one connection at a time. While Home
Assistant is connected to the watch's heart rate broadcast, other equipment
cannot use that same broadcast.
