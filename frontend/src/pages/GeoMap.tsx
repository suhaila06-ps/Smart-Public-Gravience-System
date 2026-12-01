import React, { useState, useEffect } from 'react';
import { useAuth } from '../context/AuthContext';
import { MapContainer, TileLayer, Marker, Popup } from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import L from 'leaflet';
import { MapPin, AlertCircle, Building } from 'lucide-react';

// Fix leaflet default marker icons in React
delete (L.Icon.Default.prototype as any)._getIconUrl;
L.Icon.Default.mergeOptions({
  iconRetinaUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon-2x.png',
  iconUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-icon.png',
  shadowUrl: 'https://cdnjs.cloudflare.com/ajax/libs/leaflet/1.7.1/images/marker-shadow.png',
});

export const GeoMap: React.FC = () => {
  const { token } = useAuth();
  const [markers, setMarkers] = useState<any[]>([]);
  const [hotspots, setHotspots] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const fetchGeoData = async () => {
      if (!token) return;
      try {
        const res = await fetch('/api/analytics/geographic', {
          headers: { Authorization: `Bearer ${token}` }
        });
        if (res.ok) {
          const data = await res.json();
          setMarkers(data.markers || []);
          setHotspots(data.hotspots || []);
        }
      } catch (e) {
        console.error(e);
      } finally {
        setLoading(false);
      }
    };
    fetchGeoData();
  }, [token]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold text-slate-900 dark:text-white flex items-center gap-2">
          <MapPin className="w-6 h-6 text-blue-600" />
          <span>Geographic Grievance Analytics & OpenStreetMap Visualizer</span>
        </h1>
        <p className="text-xs text-slate-500 mt-1">
          Interactive map pinpointing active complaints across NCR districts with location-based hotspot analysis.
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* District Hotspot Breakdown */}
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 shadow-sm space-y-4">
          <h2 className="text-sm font-bold text-slate-900 dark:text-white">
            District Grievance Density
          </h2>
          <div className="space-y-2 max-h-[480px] overflow-y-auto">
            {hotspots.map((h) => (
              <div
                key={h.district}
                className="p-2.5 rounded-lg bg-slate-50 dark:bg-slate-800/60 flex items-center justify-between text-xs"
              >
                <span className="font-semibold text-slate-800 dark:text-slate-200">{h.district}</span>
                <span className="px-2 py-0.5 rounded-full font-bold bg-blue-100 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300">
                  {h.count} cases
                </span>
              </div>
            ))}
          </div>
        </div>

        {/* Leaflet OpenStreetMap Container */}
        <div className="lg:col-span-3 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden shadow-sm h-[520px]">
          {loading ? (
            <div className="h-full flex items-center justify-center text-xs text-slate-500">
              Loading map data...
            </div>
          ) : (
            <MapContainer
              center={[28.6139, 77.2090]} // NCR Center
              zoom={11}
              scrollWheelZoom={false}
              style={{ height: '100%', width: '100%' }}
            >
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
              />
              {markers.map((m) => (
                <Marker key={m.id} position={[m.latitude, m.longitude]}>
                  <Popup>
                    <div className="text-xs p-1 space-y-1">
                      <div className="font-bold text-blue-600">{m.tracking_id}</div>
                      <div className="font-semibold">{m.title}</div>
                      <div className="text-slate-500">Category: {m.category}</div>
                      <div className="text-slate-500">Dept: {m.department}</div>
                      <div className="text-slate-500">Locality: {m.locality}, {m.district}</div>
                      <div className="font-bold text-amber-600">Priority: {m.priority}</div>
                    </div>
                  </Popup>
                </Marker>
              ))}
            </MapContainer>
          )}
        </div>
      </div>
    </div>
  );
};
