# 📦 Mystery Box

Resources for the [**AI Best Practices, Put to the Test: Building an IoT Product in One Hours** webinar](https://dev.blues.io/webinars/ai-best-practices-put-to-the-test-building-an-iot-product-in-one-hour/) held on December 16th, 2026.

## What We Built

**Letter Know:** the smart mailbox that lets you know when the mail's in.

<img src="logo.png" alt="Letter Know logo: a smiling blue mailbox holding a letter, with the tagline &quot;The mailbox that lets you know!&quot;" width="300">

Letter Know sits in your mailbox and tells you when the mail arrives, so you stop walking out to an empty box.

* **Mail in the box:** the time-of-flight sensor measures the distance to the floor of the box. A letter or parcel makes that distance shorter.
* **Door opened:** the accelerometer feels the door move. If the door opens and the distance drops, that's a delivery. If the door opens and the box is empty again, you collected the mail.
* **Conditions inside:** the temperature and humidity sensor tells you if a parcel is baking in the sun or getting damp.
* **At the box:** the OLED shows whether mail is waiting.
* **In the cloud:** the Notecard sends each event to Notehub.

## Notehub

* Notehub AppUID: `app:a3e1c773-da1b-4cf9-8d13-32a0575b1e44`
* Notehub ProductUID: `com.blues.mysterybox`
* <https://notehub.io/project/app:a3e1c773-da1b-4cf9-8d13-32a0575b1e44>

## In this repo

* [`firmware/`](firmware/): Zephyr firmware for the mailbox
* [`dashboard/`](dashboard/): web dashboard that reads the mailbox's data from the Notehub API
* [`marketing/`](marketing/): marketing site

## Hardware

* Notecard (either a [Notecard Cellular](https://shop.blues.com/products/notecard-cellular), [Notecard Cell+WiFi](https://shop.blues.com/products/notecard-cell-wifi), or [Notecard for Skylo](https://shop.blues.com/products/notecard-for-skylo))
* [Notecarrier CX](https://shop.blues.com/products/notecarrier-cx)
* [Adafruit VL53L1X time-of-flight distance sensor](https://www.adafruit.com/product/3967) (STEMMA QT)
* [Adafruit LIS3DH triple-axis accelerometer](https://www.adafruit.com/product/2809) (STEMMA QT)
* [Adafruit SHT40 temperature and humidity sensor](https://www.adafruit.com/product/4885) (STEMMA QT)
* [Monochrome 1.3" 128x64 OLED display](https://www.adafruit.com/product/938) (STEMMA QT)
* [Adafruit STEMMA QT 5-port hub](https://www.adafruit.com/product/5625)
* [Adafruit LTC4311 I2C extender / active terminator](https://www.adafruit.com/product/4756) (STEMMA QT)

## AI tools

* [Impeccable](https://impeccable.style): agent skill for designing the marketing site. It's in `.claude/skills/impeccable`.
* [Blues Expert MCP](https://dev.blues.io/tools-and-sdks/generative-ai-tools/blues-expert-mcp/): firmware guidance, Notecard API request validation, and Blues docs search. Server URL: `https://mcp.blues.io/expert/mcp`
* [Notehub MCP](https://dev.blues.io/tools-and-sdks/generative-ai-tools/notehub-mcp/): access to our Notehub project, devices, and events. Needs a Notehub sign-in. Server URL: `https://mcp.notehub.io/mcp`
* [ChatGPT](https://chatgpt.com): image generation.
* [Nano Banana 3](https://blog.google/innovation-and-ai/models-and-research/gemini-models/nano-banana-3/): image generation.
