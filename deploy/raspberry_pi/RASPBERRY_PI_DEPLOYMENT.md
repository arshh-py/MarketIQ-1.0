# MarketIQ – Raspberry Pi Zero 2 W Deployment Guide (512 MB RAM)

> **Important:** This guide is prepared for the later deployment phase. Complete all development and testing on your workstation first.

## 1. Hardware & OS Assumptions
- **Board:** Raspberry Pi Zero 2 W (Quad-core Cortex-A53, **512 MB RAM**)
- **OS:** Raspberry Pi OS Lite (64-bit or 32-bit Bookworm, headless without desktop GUI)
- **Storage:** 16 GB+ Class 10 / A1 microSD card

## 2. Resource considerations
The Pi Zero 2 W has not yet been tested. The following choices reduce overhead but do not establish that the application fits in 512 MB:
- **No pandas / scipy / PyTorch / Chromium**: Layer 2 statistical analytics (SMA, Z-score, IQR, growth %) uses Python's standard library (`statistics`, `math`).
- **Single-process serving**: `backend/app.py` serves both the FastAPI REST API and the pre-built Vue static bundle (`frontend/rankenberry-frontent/dist/`), eliminating any separate Node.js or Vite server on the Pi.
- **SQLite WAL mode**: Low-overhead local persistence with minimal memory footprint.

## 3. Pi Dependency List
System packages:
```bash
sudo apt update && sudo apt install -y python3 python3-venv python3-pip sqlite3 zram-tools
```
Python dependencies: see `deploy/raspberry_pi/requirements-pi.txt`. The current backend imports NumPy and Google libraries at startup, so they are required even when the legacy Google Search Console feature is unused. Resource usage has not yet been measured on a Pi Zero 2 W.

## 4. RAM Optimization Recommendations (Critical for 512 MB)
1. **Build the Vue frontend on your dev machine, NOT on the Pi:**
   Run `npm run build` on your workstation and transfer `frontend/rankenberry-frontent/dist/` to the Pi. Vite + Rollup + Plotly bundling can exceed 512 MB RAM during build.
2. **Enable ZRAM + 512 MB Swap:**
   - Configure `zram-tools` (256 MB compressed RAM swap) and ensure `/etc/dphys-swapfile` has `CONF_SWAPSIZE=512`.
3. **Run Uvicorn with 1 worker & bounded concurrency:**
   - `--workers 1 --limit-concurrency 20 --timeout-keep-alive 5`
   - Set `MALLOC_ARENA_MAX=2` to prevent glibc arena memory fragmentation.
4. **Enforce systemd memory caps:**
   - `MemoryHigh=260M` and `MemoryMax=340M` in `marketiq.service`.
5. **Disable GPU / desktop memory overhead:**
   - Use Raspberry Pi OS **Lite** (no X11/Wayland) and set `gpu_mem=16` in `/boot/firmware/config.txt`.

## 5. Installation Instructions (Later Phase)
1. On your dev machine, build the frontend:
   ```bash
   cd frontend/rankenberry-frontent
   npm run build
   ```
2. Transfer the repository (excluding `.venv`, `node_modules`, and `.git`) to `/opt/marketiq` on the Raspberry Pi via `rsync` or `scp`.
3. SSH into the Pi and run:
   ```bash
   chmod +x /opt/marketiq/deploy/raspberry_pi/deploy_pi.sh
   /opt/marketiq/deploy/raspberry_pi/deploy_pi.sh /opt/marketiq
   ```
4. Edit `/opt/marketiq/backend/.env` with your API keys (or leave blank to run in clearly-labelled DEMO MODE), then restart:
   ```bash
   sudo systemctl restart marketiq.service
   ```
5. Access MarketIQ on your local network at `http://<raspberry-pi-ip>:5001`.
