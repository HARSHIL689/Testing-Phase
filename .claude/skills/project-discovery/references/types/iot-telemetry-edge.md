# Devices, sensors and telemetry

Matches the architecture skill: sysdesign-type-iot-telemetry-edge. This guide says where problems usually hide. It is not a requirement: take every expected result from the project's own documents, and ask if they do not say.

## What must never go wrong

- Readings are counted twice or lost
- A failed firmware update makes devices useless
- A wrong clock puts data on the wrong day
- One device can send data as another

## What to look at, by suite

| Suite | Look at |
|---|---|
| unit | decoding of messages, units, limits, alarm rules exactly at the threshold |
| integration | duplicates, wrong order, late data after days offline, wrong clock, broken message, unknown device; command that is never confirmed |
| database | one row per device and time; retention and summaries |
| api | device registration, blocked device, commands |
| security | each device has its own identity; a device cannot read or write for another |
| performance | expected messages per second; all devices reconnecting after an outage |
| non-functional | firmware update interrupted, refused signature, going back |

## Ask if the documents do not say

- How long may a device be offline without losing data?
- Which time counts: device or server?
- When must an alarm arrive?

## Tools that fit

Suggestion: a device simulator, a local MQTT broker in a container, k6 or Locust.

## Easy to get wrong

- Simulated devices do not prove that the hardware works: name that as not tested.
