# LAST RUN — County Lines

An original 3D open-world driving game workspace for the Steam Deck.

## Current foundation

This workspace imports the gameplay foundation from **Overdrive City** by Weiping Yan (https://github.com/appleweiping/overdrive-city), licensed under the MIT License. The upstream project is not modified. Its MIT license is included in this folder.

The imported foundation includes a procedurally generated city, third-person on-foot movement, drivable and stealable cars, traffic, pedestrians, police pursuits, wanted levels, missions, day/night lighting, audio, weapons, and a minimap.

## Run locally

Requires a modern browser with WebGL2 and an internet connection for the Three.js module loaded from jsDelivr.

From this folder, run:

```bash
python -m http.server 8000
```

Then open http://localhost:8000.

## Current status — work in progress

- [x] Separate Git branch and LAST-RUN folder created.
- [x] MIT-licensed gameplay source imported.
- [x] Game title changed to LAST RUN.
- [ ] Steam Deck gamepad controls.
- [ ] Visual upgrade using properly licensed higher-quality assets.
- [ ] Steam Deck performance tuning and resolution settings.
- [ ] Linux/Steam Deck packaging and real-device testing.

**Important:** This is not yet a finished Steam Deck build. The imported game was originally designed for keyboard and mouse, and has not yet been tested on a Steam Deck. Do not treat the current source as a verified playable Deck release.

## License and attribution

The imported source is distributed under the MIT License; see [LICENSE](LICENSE). The original project and its author retain their copyright. LAST RUN is an independent adaptation and is not affiliated with Rockstar Games or any other commercial game publisher.
