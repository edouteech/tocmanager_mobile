from pathlib import Path
import os
import yaml

EDGE_DIR = Path(__file__).resolve().parent.parent


def test_edge_yaml_files_are_valid():
    compose_data = yaml.safe_load((EDGE_DIR / "docker-compose.edge.yml").read_text(encoding="utf-8"))
    services = compose_data["services"]
    assert {"mosquitto", "mediamtx", "ffmpeg-cam-caisse", "ffmpeg-cam-rayon", "frigate"} <= set(services.keys())

    mtx_data = yaml.safe_load((EDGE_DIR / "mediamtx.yml").read_text(encoding="utf-8"))
    assert mtx_data["rtsp"] is True
    assert mtx_data["hls"] is True
    assert mtx_data["webrtc"] is True

    frigate_data = yaml.safe_load((EDGE_DIR / "frigate" / "config.yml").read_text(encoding="utf-8"))
    assert frigate_data["mqtt"]["enabled"] is True
    assert frigate_data["mqtt"]["host"] == "mosquitto"
    assert {"akp_caisse_1", "akp_rayon_1"} <= set(frigate_data["cameras"].keys())

    cam_caisse = frigate_data["cameras"]["akp_caisse_1"]
    assert cam_caisse["zones"]["zone_caisse"]["inertia"] >= 2
    assert cam_caisse["review"]["alerts"]["required_zones"] == ["zone_caisse"]
    assert cam_caisse["review"]["detections"]["required_zones"] == ["zone_caisse"]

    cam_rayon = frigate_data["cameras"]["akp_rayon_1"]
    assert cam_rayon["zones"]["zone_rayon"]["inertia"] >= 2
    assert cam_rayon["review"]["alerts"]["required_zones"] == ["zone_rayon"]


def test_gitignore_and_download_script_ready():
    gitignore_text = (EDGE_DIR / ".gitignore").read_text(encoding="utf-8")
    assert "sample_videos/*.mp4" in gitignore_text
    assert ".env" in gitignore_text

    script_path = EDGE_DIR / "scripts" / "download_sample_videos.sh"
    assert script_path.is_file()
    assert os.access(script_path, os.X_OK)
    script_text = script_path.read_text(encoding="utf-8")
    assert "--quick" in script_text
    assert "ftyp" in script_text
