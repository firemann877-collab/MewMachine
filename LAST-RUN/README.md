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

Then open http://localhost:8000. On Steam Deck, use Desktop Mode and a Chromium-based browser for this early browser build. Connect a controller before launching; press a controller button if the browser does not detect it immediately.\n\n## Controller controls (initial mapping)\n\n- Left stick: move / steer\n- Right stick: camera\n- A: enter or exit vehicle\n- B: handbrake on foot / in car\n- X: cycle weapon\n- Y: weapon slot 1; left bumper: slot 2; D-pad down: slot 3\n- Right bumper: fire\n- Right trigger: accelerate; left trigger: brake / reverse\n- Menu / Start: pause or resume

## Current status — work in progress

- [x] Separate Git branch and LAST-RUN folder created.
- [x] MIT-licensed gameplay source imported.
- [x] Game title changed to LAST RUN.
- [x] Initial standard gamepad support (left-stick movement/driving, right-stick camera, A enter/exit, B handbrake, X weapon cycle, right bumper fire, triggers throttle/brake).\n- [ ] Verify mappings and pointer-lock behavior on Steam Deck hardware.
- [ ] Visual upgrade using properly licensed higher-quality assets.
- [ ] Steam Deck performance tuning and resolution settings.
- [ ] Linux/Steam Deck packaging and real-device testing.

**Important:** This is not yet a finished Steam Deck build. The imported game was originally designed for keyboard and mouse, and has not yet been tested on a Steam Deck. Do not treat the current source as a verified playable Deck release.

## License and attribution

The imported source is distributed under the MIT License; see [LICENSE](LICENSE). The original project and its author retain their copyright. LAST RUN is an independent adaptation and is not affiliated with Rockstar Games or any other commercial game publisher.


## Quick preview

A GitHub Pages deployment workflow is included in `.github/workflows/deploy-last-run.yml`. GitHub currently blocks the workflow from creating the Pages site automatically. To publish the browser preview, open repository **Settings → Pages → Build and deployment → Source: GitHub Actions**. Then rerun the workflow from the Actions tab. Once it succeeds, the game will be available in a browser without installing a local server.
