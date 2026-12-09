import React, { useEffect, useState } from 'react';
import { Radio, Video } from 'lucide-react';
import { Camera } from '../../types';
import { LiveStreamPlayer } from './LiveStreamPlayer';

interface LiveCamerasTabProps {
  cameras: Camera[];
}

export const LiveCamerasTab: React.FC<LiveCamerasTabProps> = ({ cameras }) => {
  const [selectedId, setSelectedId] = useState<string>('');

  useEffect(() => {
    if (cameras.length === 0) {
      setSelectedId('');
      return;
    }
    if (!cameras.some((c) => c.id === selectedId)) {
      setSelectedId(cameras[0].id);
    }
  }, [cameras, selectedId]);

  const activeCamera = cameras.find((c) => c.id === selectedId) || cameras[0];

  if (!activeCamera) {
    return (
      <div className="card-toc p-10 text-center space-y-2">
        <Radio className="w-8 h-8 text-[#29ABE2] mx-auto" />
        <p className="text-sm font-bold text-[#1C2B3A] dark:text-white">
          Aucune caméra configurée sur ce magasin
        </p>
        <p className="text-xs text-[#5A7184] dark:text-slate-400">
          Déclarez une caméra dans l&apos;onglet « Caméras &amp; Boîtiers » pour ouvrir le direct.
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
        {cameras.map((cam) => {
          const isSelected = cam.id === activeCamera.id;
          return (
            <button
              key={cam.id}
              type="button"
              onClick={() => setSelectedId(cam.id)}
              className={`text-left p-3.5 rounded-2xl border transition flex items-center justify-between gap-3 ${
                isSelected
                  ? 'border-[#29ABE2] bg-[#F0F9FE] dark:bg-[#29ABE2]/15'
                  : 'border-[#E8EFF5] dark:border-dark-600 bg-white dark:bg-dark-800 hover:border-[#29ABE2]/50'
              }`}
            >
              <div className="flex items-center gap-2.5 min-w-0">
                <div className="w-9 h-9 rounded-xl bg-[#E8F5FD] dark:bg-dark-700 text-[#29ABE2] flex items-center justify-center shrink-0">
                  <Video className="w-4 h-4" />
                </div>
                <div className="min-w-0">
                  <div className="text-xs font-bold text-[#1C2B3A] dark:text-white truncate">
                    {cam.name}
                  </div>
                  <div className="text-[11px] font-mono text-[#5A7184] dark:text-slate-400 truncate">
                    {cam.stream_key}
                  </div>
                </div>
              </div>
              <span className={cam.status === 'online' ? 'badge-toc-success' : 'badge-toc-warning'}>
                {cam.status === 'online' ? 'En ligne' : 'Hors ligne'}
              </span>
            </button>
          );
        })}
      </div>

      <LiveStreamPlayer camera={activeCamera} />
    </div>
  );
};
