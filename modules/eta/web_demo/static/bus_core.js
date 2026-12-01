/**
 * Shared client utilities for Passenger (/) and Debug (/debug) UIs.
 * No UI/theme assumptions; pure formatting, API fetch wrapper, and Leaflet icon builders.
 */
(function (global) {
  'use strict';

  function escapeHtml(value) {
    if (value === null || value === undefined) return '';
    return String(value)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

  function normalizeText(value) {
    return String(value || '')
      .toLowerCase()
      .normalize('NFD')
      .replace(/[\u0300-\u036f]/g, '')
      .replace(/đ/g, 'd')
      .trim();
  }

  function formatDistance(meters) {
    const m = Math.max(0, Math.round(Number(meters) || 0));
    if (m >= 1000) return `${(m / 1000).toFixed(1)} km`;
    return `${m} m`;
  }

  function formatDuration(seconds) {
    const s = Math.max(0, Math.round(Number(seconds) || 0));
    if (s < 60) return `${s}s`;
    const mins = Math.floor(s / 60);
    const rem = s % 60;
    return rem > 0 ? `${mins} phút ${rem}s` : `${mins} phút`;
  }

  function formatClock(bus) {
    if (bus && bus.estimated_arrival_time) return String(bus.estimated_arrival_time);
    if (bus && bus.arrival_time_epoch) {
      const d = new Date(bus.arrival_time_epoch * 1000);
      return d.toLocaleTimeString('vi-VN', { hour12: false });
    }
    return '--:--:--';
  }

  function trafficMeta(status) {
    if (status === 'THONG_THOANG') return { label: 'Thông thoáng', cls: 'tone-ok' };
    if (status === 'UN_TAC') return { label: 'Ùn tắc', cls: 'tone-danger' };
    return { label: 'Bình thường', cls: 'tone-warn' };
  }

  function fallbackLabel(reason) {
    const map = {
      ok: 'ML Calibrated',
      cold_start_causal: 'Chưa đủ lịch sử GPS',
      model_unavailable: 'Mô hình chưa sẵn sàng',
      unknown_route: 'Tuyến ngoài tập huấn luyện',
      predict_error: 'Lỗi suy luận ML',
    };
    return map[reason] || 'Ước tính nền';
  }

  async function fetchJson(url) {
    try {
      const res = await fetch(url);
      if (!res.ok) {
        let detail = `HTTP ${res.status}`;
        try {
          const errBody = await res.json();
          if (errBody && errBody.detail) detail = `${detail}: ${errBody.detail}`;
        } catch (_) {}
        return { ok: false, status: res.status, data: null, error: detail };
      }
      const data = await res.json();
      return { ok: true, status: res.status, data, error: null };
    } catch (err) {
      return { ok: false, status: 0, data: null, error: err && err.message ? err.message : 'Lỗi kết nối mạng' };
    }
  }

  function createBusIcon(vehicle, options) {
    const opts = options || {};
    const isLeading = Boolean(opts.isLeading);
    const leadingText = opts.leadingText || '';
    const src = vehicle.telemetry_source === 'timbus' ? 'timbus' : 'busmap';
    const deg = Number(vehicle.deg || 0);
    const size = isLeading ? 42 : 32;
    const classes = ['bus-pin', `src-${src}`];
    if (isLeading) classes.push('is-leading');
    if (opts.isFocused) classes.push('is-focused');

    const badgeHtml = isLeading && leadingText
      ? `<div class="leading-bus-tag">${escapeHtml(leadingText)}</div>`
      : '';

    const html = `
      <div class="${classes.join(' ')}">
        ${badgeHtml}
        ${isLeading ? '<span class="leading-pulse" aria-hidden="true"></span>' : ''}
        <div class="bus-arrow" style="transform: rotate(${deg}deg)">
          <svg viewBox="0 0 24 24" width="${isLeading ? 20 : 16}" height="${isLeading ? 20 : 16}" fill="currentColor" aria-hidden="true">
            <path d="M12 2L4.5 20.29l.71.71L12 18l6.79 3 .71-.71z"/>
          </svg>
        </div>
      </div>
    `;

    return L.divIcon({
      className: 'bus-div-icon',
      html,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
    });
  }

  function createStationIcon(isPinned) {
    const size = isPinned ? 22 : 13;
    return L.divIcon({
      className: 'station-div-icon',
      html: `<div class="station-dot ${isPinned ? 'is-pinned' : ''}"></div>`,
      iconSize: [size, size],
      iconAnchor: [size / 2, size / 2],
    });
  }

  function _popupRow(label, value) {
    return `<div class="bus-pop-row"><span>${escapeHtml(label)}</span><b>${escapeHtml(value)}</b></div>`;
  }

  function _coord(v) {
    const lat = Number(v.lat);
    const lng = Number(v.lng);
    if (!Number.isFinite(lat) || !Number.isFinite(lng)) return '--';
    return `${lat.toFixed(5)}, ${lng.toFixed(5)}`;
  }

  function _stamp(v) {
    const iso = v.updated_at || v.busmap_updated_at;
    if (!iso) return '--';
    const ms = Date.parse(iso);
    const text = String(iso).length >= 19 ? String(iso).substring(11, 19) : String(iso);
    if (!Number.isFinite(ms)) return text;
    return `${text} (${Math.max(0, Math.round((Date.now() - ms) / 1000))}s trước)`;
  }

  function busPopupHtml(state) {
    const v = state.vehicle || {};
    const eta = state.etaBus;
    const ctx = state.ctx || {};
    let etaHtml;
    if (ctx.stationOrder === null || ctx.stationOrder === undefined) {
      etaHtml = '<div class="bus-pop-note">Không xác định được trạm đích để tính ETA.</div>';
    } else if (state.etaLoading) {
      etaHtml = '<div class="bus-pop-note">Đang tải ETA…</div>';
    } else if (state.etaError) {
      etaHtml = `<div class="bus-pop-note is-warn">ETA không khả dụng: ${escapeHtml(state.etaError)}</div>`;
    } else if (!eta) {
      etaHtml = '<div class="bus-pop-note">Xe không tiếp cận trạm đích đã chọn.</div>';
    } else {
      const arrival = eta.estimated_arrival_time || eta.optimistic_arrival_time || '--';
      etaHtml = `<div class="bus-pop-eta">${escapeHtml(eta.display_text || `${Math.round(Number(eta.eta_seconds) || 0)} giây`)} · đến ${escapeHtml(arrival)}</div>
        ${_popupRow('Còn lại', `${Math.round(Number(eta.distance_to_station_m) || 0)} m · ${eta.stops_remaining ?? '--'} trạm`)}`;
    }
    const dir = Number(v.direction) === 1 ? 'Chiều về' : 'Chiều đi';
    return `<div class="bus-pop">
      <div class="bus-pop-title">${escapeHtml(v.plate || 'Không rõ biển số')}</div>
      <div class="bus-pop-sub">${escapeHtml(ctx.routeLabel || state.routeLabel || `Tuyến ${v.route_id ?? '--'}`)} · ${dir}</div>
      ${_popupRow('Tọa độ', _coord(v))}
      ${_popupRow('Vận tốc', `${(Number(v.speed_kmh) || 0).toFixed(1)} km/h`)}
      ${_popupRow('GPS cập nhật', _stamp(v))}
      <div class="bus-pop-sep"></div>
      ${ctx.stationOrder === null || ctx.stationOrder === undefined ? etaHtml : _popupRow('Trạm đích', state.targetName || ctx.stationName || `#${Number(ctx.stationOrder) + 1}`) + etaHtml}
    </div>`;
  }

  function createBusPopupController(options) {
    const opts = options || {};
    let current = null;
    let token = 0;

    function close() {
      if (current && current.marker) current.marker.closePopup();
      current = null;
    }

    function attach(marker, vehicleId) {
      if (marker._busPopupBound) return;
      marker._busPopupBound = true;
      marker.bindPopup('');
      marker.on('click', () => {
        current = { marker, vehicleId };
        refresh();
      });
      marker.on('popupclose', () => {
        if (current && current.marker === marker) current = null;
      });
    }

    async function refresh() {
      if (!current) return;
      const myToken = ++token;
      const v = opts.getVehicle(current.vehicleId);
      if (!v) {
        close();
        return;
      }
      const ctx = opts.getContext(v) || {};
      let etaBus = null;
      let etaError = null;
      let targetName = ctx.stationName || '';
      const targetKnown = ctx.routeId !== null && ctx.routeId !== undefined
        && ctx.stationOrder !== null && ctx.stationOrder !== undefined;
      if (targetKnown) {
        current.marker.setPopupContent(busPopupHtml({ vehicle: v, ctx, targetName, etaBus: null, etaError: null, etaLoading: true }));
        if (!current.marker.isPopupOpen()) current.marker.openPopup();
      }
      if (targetKnown) {
        const q = `/api/station-eta?route_id=${encodeURIComponent(ctx.routeId)}`
          + `&direction=${encodeURIComponent(ctx.direction)}`
          + `&station_order=${encodeURIComponent(ctx.stationOrder)}`;
        const res = await opts.fetchJson(q);
        if (myToken !== token || !current) return;
        if (!res.ok) {
          etaError = res.error;
        } else {
          const d = res.data || {};
          targetName = (d.target_station && d.target_station.station_name) || targetName;
          etaBus = (d.buses || []).find((b) => Number(b.vehicle_id) === Number(v.id)) || null;
        }
      }
      const html = busPopupHtml({ vehicle: v, ctx, targetName, etaBus, etaError });
      if (myToken !== token || !current) return;
      current.marker.setPopupContent(html);
      if (!current.marker.isPopupOpen()) current.marker.openPopup();
    }

    return { attach, refresh, close };
  }

  global.BusCore = {
    escapeHtml,
    normalizeText,
    formatDistance,
    formatDuration,
    formatClock,
    trafficMeta,
    fallbackLabel,
    fetchJson,
    createBusIcon,
    createStationIcon,
    busPopupHtml,
    createBusPopupController,
  };
})(window);
