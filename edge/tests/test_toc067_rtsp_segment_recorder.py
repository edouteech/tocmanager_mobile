import os
from pathlib import Path
from unittest.mock import MagicMock

from edge.agent.config import EdgeAgentConfig
from edge.agent.continuous_recorder import ContinuousRecordingManager
from edge.agent.rtsp_segment_recorder import RtspSegmentRecorder
from edge.agent.worker import EdgeAgentWorker


class _FakeProc:
    def __init__(self, returncode=None):
        self._rc = returncode
        self.terminated = False
        self.killed = False

    def poll(self):
        return self._rc

    def terminate(self):
        self.terminated = True
        self._rc = 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        self.killed = True
        self._rc = -9


def test_rtsp_segment_recorder_lifecycle_add_crash_and_remove(tmp_path):
    launched = []

    def fake_popen(cmd, stdout=None, stderr=None):
        proc = _FakeProc()
        launched.append((cmd, proc))
        return proc

    recorder = RtspSegmentRecorder(
        rtsp_base_url="rtsp://mediamtx:8554/",
        recordings_dir=tmp_path,
        segment_seconds=60,
        popen_fn=fake_popen,
    )

    # 1. Start two cameras
    assert recorder.reconcile(["cam-caisse", "cam-rayon"]) == 2
    assert len(launched) == 2
    cmd_caisse = launched[0][0]
    assert "-rtsp_transport" in cmd_caisse and "tcp" in cmd_caisse
    assert "rtsp://mediamtx:8554/cam-caisse" in cmd_caisse
    assert "-segment_time" in cmd_caisse and "60" in cmd_caisse
    assert "movflags=frag_keyframe+empty_moov+default_base_moof" in cmd_caisse
    assert (tmp_path / "cam-caisse").is_dir()

    # 2. Steady state: both running -> 0 restarts
    assert recorder.reconcile(["cam-caisse", "cam-rayon"]) == 0

    # 3. Simulate crash on cam-caisse & removal of cam-rayon
    launched[0][1]._rc = 1
    assert recorder.reconcile(["cam-caisse"]) == 1
    assert launched[1][1].terminated is True
    assert len(launched) == 3
    assert "rtsp://mediamtx:8554/cam-caisse" in launched[2][0]

    # 4. Stop all
    recorder.stop_all()
    assert launched[2][1].terminated is True


def test_continuous_recorder_prunes_old_finalized_segments_only(tmp_path):
    cam_dir = tmp_path / "cam-caisse"
    cam_dir.mkdir(parents=True)
    mp4_header = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"

    files = []
    for i in range(4):
        p = cam_dir / f"seg_0{i}.mp4"
        p.write_bytes(mp4_header + f"payload-{i}".encode("ascii"))
        os.utime(p, (1_700_000_000 + i * 60, 1_700_000_000 + i * 60))
        files.append(p)

    api_client = MagicMock()
    api_client.upload_recording_segment.side_effect = [
        {"id": "rec-0"},
        {"id": "rec-1"},
        {"id": "rec-2"},
        {"id": "rec-3"},
    ]

    mgr = ContinuousRecordingManager(recordings_dir=tmp_path, segment_seconds=60, keep_segments=2)
    uploaded = mgr.sync_once(api_client)
    assert uploaded == 4

    # 3 finalized segments (seg_00, seg_01, seg_02) + 1 active (seg_03). keep_segments=2 -> seg_00 pruned.
    remaining = sorted(p.name for p in cam_dir.glob("*.mp4"))
    assert remaining == ["seg_01.mp4", "seg_02.mp4", "seg_03.mp4"]


def test_worker_reconciles_rtsp_recorder_from_heartbeat_cameras(tmp_path):
    api_client = MagicMock()
    api_client.list_cameras.return_value = [
        {"stream_key": "cam-caisse", "is_active": True},
        {"stream_key": "cam-off", "is_active": False},
    ]
    api_client.send_heartbeat.return_value = {"updated_cameras": 1}

    rtsp_recorder = MagicMock()
    continuous_recorder = MagicMock()
    continuous_recorder.sync_once.return_value = 0

    cfg = EdgeAgentConfig(
        api_url="http://localhost:8000/api/v1",
        edge_token="tok-123",
        recording_mode="continuous",
        recordings_dir=tmp_path,
        self_record_rtsp=True,
    )
    worker = EdgeAgentWorker(
        cfg,
        api_client=api_client,
        continuous_recorder=continuous_recorder,
        rtsp_recorder=rtsp_recorder,
    )
    worker.run_heartbeat_once()
    worker.sync_recordings_once()

    rtsp_recorder.reconcile.assert_called_once_with(["cam-caisse"])
    continuous_recorder.sync_once.assert_called_once_with(api_client)
