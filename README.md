# live-earth-data

Free public Earth and space data, collected about every 30 minutes for the Live Earth globe.

- `update.py` collects the data (Python standard library only).
- `.github/workflows/update.yml` runs it. To stop it, open **Actions > Update data** and choose **Disable workflow**.
- Each run stays on for about 5 hours and collects every 30 minutes. The next scheduled run waits and takes over.
- `cables.py` collects undersea cables, only when started by hand or changed.
- The newest result is `feed.json` on the `data` branch. If a source fails, its last good answer stays, and the reason is listed under `missed`.

No private data and no personal keys are stored here. NASA's public `DEMO_KEY` is used once a day.

## Sources

US Aviation Weather Center, NOAA (NDBC, SWPC, Tides and Currents, tsunami.gov), USGS, NASA EONET, NASA NeoWs, NASA JPL, Smithsonian Global Volcanism Program, GDACS, OpenSky Network, The Space Devs Launch Library 2, TLE API, World Bank (CC BY 4.0). Undersea cables on the `maps` branch: © OpenStreetMap contributors, ODbL. The data belongs to these providers under their own terms.
