# Stack Docker de Simulation Edge — TocManager Vidéosurveillance

Cette stack simule un boîtier boutique complet (`MediaMTX` + `FFmpeg` + `Frigate` + `Mosquitto`) à partir de vidéos `.mp4` téléchargées sur Internet ou filmées au téléphone, sans aucune caméra IP physique.

## 1. Prérequis

- Docker Engine + Docker Compose v2 (`docker compose version`)
- `curl` et `python3` pour récupérer les vidéos d'exemple libre de droits (`intel-iot-devkit/sample-videos`, licence Apache-2.0)

## 2. Démarrage rapide

```bash
cd edge
cp .env.example .env
./scripts/download_sample_videos.sh
docker compose -f docker-compose.edge.yml --env-file .env up -d
```

Pour un test ultra-rapide (uniquement un petit clip de 493 Ko) :

```bash
./scripts/download_sample_videos.sh --quick
```

## 3. Flux et interfaces exposés en local

- **RTSP MediaMTX** : `rtsp://localhost:8554/akp_caisse_1` et `rtsp://localhost:8554/akp_rayon_1`
- **HLS Low-Latency** : `http://localhost:8888/akp_caisse_1/index.m3u8`
- **WebRTC / WHEP** : `http://localhost:8889/akp_caisse_1/whep`
- **Interface NVR Frigate** : `http://localhost:5000`
- **Broker MQTT Frigate** : `localhost:1883` (`frigate/events`)

## 4. Tester avec vos propres vidéos MP4 (téléphone / boutique)

1. Copiez vos fichiers `.mp4` (H.264 recommandé) dans `edge/sample_videos/`.
2. Renseignez `CAM1_VIDEO_FILE=mon_clip.mp4` dans `edge/.env`.
3. Redémarrez le flux : `docker compose -f docker-compose.edge.yml up -d --force-recreate ffmpeg-cam-caisse`.

*(Les `.mp4` placés dans `edge/sample_videos/` et `edge/.env` sont ignorés par `.gitignore`.)*
