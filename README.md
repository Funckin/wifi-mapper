# WiFi heatmap for my apartment

This is a personal hobby project for finding the dead spots in my own apartment's WiFi. It isn't meant as a general tool. You carry a Raspberry Pi from room to room, tap where you're standing on a floor plan on your phone, and hit "Measure here". The Pi reads the signal strength in dBm and the point lands on a heatmap drawn over the floor plan. A handful of readings per room is enough to see where the router reaches and where it gives up.

There isn't much to it. `rssi_reader.c` is a tiny C program that runs `iw dev wlan0 link` and prints the signal as a single number, like `-47`. `app.py` is a Flask server that calls it, saves every point in a SQLite database (`data/wifi.db`, handled by `db.py`) and serves the page in `templates/index.html`. Each reading is one row in a `measurements` table with its position, signal, an optional room name and a timestamp. You can type the room into the box next to "Measure here"; it stays filled in, so you only set it when you walk into a new room. The live heatmap comes from heatmap.js on a CDN (jsDelivr). If the CDN can't be reached, measuring still works, you just don't get the colors.

The color scale is fixed at -90 dBm (bad) to -30 dBm (about as good as it gets). I picked a fixed range on purpose. Scaling to the min and max of your own data makes a 3 dB difference look like the whole spectrum, which is misleading.

The two heatmaps use different colors, so don't mix them up. The live one on the page is heatmap.js's blue (weak) to red (strong), with a key under the floor plan. Its opacity also follows the signal, so the weakest readings show up faintly or not at all. The analysis picture uses red (weak) to green (strong) and is the one to trust for finding dead spots.

![Analysis heatmap over the floor plan](analysis_output/heatmap.png)

The floor plan is my apartment (`static/floorplan.png`). Swap in your own image to use it somewhere else; positions are stored as fractions of the image, so any size works. `data/points.json` holds a few readings from before the project used SQLite. They are imported into the database once, on the first start, so delete that file first if you want to start empty.

To set it up on the Pi:

```bash
sudo apt install iw build-essential
python3 -m venv venv
source venv/bin/activate
python3 run.py
```

`run.py` does the rest. It installs the Python packages, builds `rssi_reader` with `make`, takes one test reading so you see right away if something is wrong, and starts the server. It then prints the address to open on your phone, which has to be on the same network. Next time you only need `source venv/bin/activate` and `python3 run.py`.

If your WiFi adapter isn't `wlan0`, set it when you start: `WLAN_INTERFACE=wlan1 python3 run.py`. Flask's debug mode is off because its debugger lets anyone on the network run code; turn it on with `FLASK_DEBUG=1` only while developing.

You can also do the steps by hand: `pip install -r requirements.txt -r requirements-analysis.txt`, then `make`, then `./rssi_reader wlan0` (should print something like `-47`) and `python3 app.py`. `hostname -I` gives you the Pi's IP.

When you're done walking around, press "Run analysis" on the page. It runs `analysis.py`, which reports the strongest, weakest, average and median readings, a per-room breakdown (a `GROUP BY` query, weakest room first) and draws two pictures: a smoothed heatmap over the floor plan and a histogram of all the readings. Both get saved to `analysis_output/`. You can also skip the button and run `python3 analysis.py` yourself.
