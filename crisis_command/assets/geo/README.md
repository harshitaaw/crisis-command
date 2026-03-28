# Bundled globe assets (offline)

These files let the world map work **without** fetching GeoJSON or earth textures from the internet (Qt WebEngine often blocks or fails those requests from `setHtml` pages).

| File | Purpose |
|------|---------|
| `world.geojson` | Country polygons (~177 countries), `FeatureCollection` with `properties.name` |
| `earth-night.jpg` | Globe night texture |
| `earth-topology.png` | Bump map |

If anything is missing, `worldmap_screen.py` falls back to remote URLs (may still fail depending on network / policy).

To refresh assets (PowerShell):

```powershell
Invoke-WebRequest -Uri "https://raw.githubusercontent.com/holtzy/D3-graph-gallery/master/DATA/world.geojson" -OutFile "world.geojson"
Invoke-WebRequest -Uri "https://unpkg.com/three-globe@2.31.0/example/img/earth-night.jpg" -OutFile "earth-night.jpg"
Invoke-WebRequest -Uri "https://unpkg.com/three-globe@2.31.0/example/img/earth-topology.png" -OutFile "earth-topology.png"
```
