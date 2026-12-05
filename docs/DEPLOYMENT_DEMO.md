# Restricted public demonstration

The public demo is a static GitHub Pages site. The Pages workflow builds one HTML
file from the synthetic QLX-ALPHA statistics shared with `backend/demo_app.py`.
The deployment contains no API runtime, forms, JavaScript, local data stores, or
upload endpoints.

Build locally with `python demo-site/build.py _site` after installing FastAPI.
Run the complete terminal on loopback for interactive research. Keep its backend
and research store private.
