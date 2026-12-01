# RESQ AI — 3-Minute Live Demo Script

1. **Command Center Overview (0:00–0:45)**
   - Open `app.py` in browser; point out the **SAMPLE DATA ACTIVE** banner, dark navy Glassmorphism Bento layout, `DataOrigin` badges, and AI Mode badge (`Rule-based fallback` or `Groq LLM`).
2. **Geospatial Map & Honesty Controls (0:45–1:30)**
   - Show the Folium hero map: solid rings (`VERIFIED`), dashed rings (`ESTIMATED`), and explain why `smp-det-03` (`UNAVAILABLE` due to missing GNSS) is intentionally omitted from the map and listed in the Detection Records table.
3. **Explainable Severity & 10m Accuracy (1:30–2:15)**
   - Show the Severity Evidence horizontal bar chart and the Georeferencing Accuracy gauge vs the `10 m` target.
4. **Human-in-the-Loop & Exports (2:15–3:00)**
   - Click **Approve** on `rec-01` (noting *"Recommendation only, human decision required"*), then download **GeoJSON** / **PDF** from the Exports tab.
