(function () {
  'use strict';

  const C = window.BusCore;
  const DEFAULT_POLL_MS = 15000;
  const TIMBUS_POLL_MS = 5000;

  const routeInput = document.getElementById('dbgRouteInput');
  const routeDropdown = document.getElementById('dbgRouteDropdown');
  const dirGoBtn = document.getElementById('dbgDirGo');
  const dirBackBtn = document.getElementById('dbgDirBack');
  const pauseBtn = document.getElementById('dbgPauseBtn');
  const refreshBtn = document.getElementById('dbgRefreshBtn');
  const countdownEl = document.getElementById('dbgCountdown');
  const healthBadge = document.getElementById('dbgHealthBadge');
  const healthText = document.getElementById('dbgHealthText');

  const stationSelect = document.getElementById('dbgStationSelect');
  const etaChips = document.getElementById('dbgEtaChips');
  const etaAlert = document.getElementById('dbgEtaAlert');
  const etaTbody = document.getElementById('dbgEtaTbody');
  const cntApproaching = document.getElementById('cntApproaching');

  const liveChips = document.getElementById('dbgLiveChips');
  const liveAlert = document.getElementById('dbgLiveAlert');
  const fleetTbody = document.getElementById('dbgFleetTbody');
  const cntFleet = document.getElementById('cntFleet');
  const incidentsChips = document.getElementById('dbgIncidentsChips');
  const incidentsTbody = document.getElementById('dbgIncidentsTbody');
  const cntIncidents = document.getElementById('cntIncidents');
  const systemGrid = document.getElementById('dbgSystemGrid');
  const workspaceEl = document.getElementById('dbgWorkspace');
  const splitterEl = document.getElementById('dbgSplitter');

  const tabs = Array.from(document.querySelectorAll('[role="tab"]'));
  const panels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

  const map = L.map('dbgMap', { zoomControl: true }).setView([21.0285, 105.8542], 13);
  L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
    maxZoom: 19,
    attribution: 'Tiles &copy; Esri',
  }).addTo(map);

  const shapeLayer = L.layerGroup().addTo(map);
  const incidentLayer = L.layerGroup().addTo(map);
  const stationLayer = L.layerGroup().addTo(map);
  const busLayer = L.layerGroup().addTo(map);
  const incidentLayersByKey = new Map();

  let catalog = [];
  let currentRouteId = null;
  let currentRouteMeta = null;
  let currentDirection = 0;
  let currentStations = [];
  let pinnedOrder = null;
  let latestVehicles = [];
  let leadingBusInfo = null;
  let routeIncidents = [];
  let routeIncidentFetchedAt = null;
  let incidentScope = 'route';
  let globalIncidentSnapshot = null;
  let incidentToken = 0;
  let generation = 0;

  let activePollMs = DEFAULT_POLL_MS;
  let countdownSec = 15;
  let isPaused = false;
  let isPolling = false;
  let pollTimer = null;
  let countdownTimer = null;
  let busMarkers = new Map();
  let stationMarkers = new Map();

  // Accessible Tabs
  const busPopups = C.createBusPopupController({
    getVehicle: (id) => latestVehicles.find((v) => v.id === id),
    getContext: (v) => {
      let order = pinnedOrder;
      let name = '';
      if (order !== null && order !== undefined) {
        const st = currentStations.find((s) => s.station_order === Number(order));
        name = st ? st.station_name : '';
      } else if (v.next_station_id !== null && v.next_station_id !== undefined) {
        const st = currentStations.find((s) => s.station_id === v.next_station_id);
        if (st) { order = st.station_order; name = st.station_name; }
      }
      return {
        routeId: currentRouteId,
        direction: currentDirection,
        stationOrder: order,
        stationName: name,
        routeLabel: currentRouteMeta ? `${currentRouteMeta.route_no} — ${currentRouteMeta.name}` : '',
      };
    },
    fetchJson: C.fetchJson,
  });

  function activateTab(tab) {
    for (const t of tabs) {
      const selected = t === tab;
      t.setAttribute('aria-selected', selected ? 'true' : 'false');
      t.tabIndex = selected ? 0 : -1;
    }
    const targetId = tab.dataset.panel;
    for (const p of panels) {
      p.hidden = p.id !== targetId;
    }
  }

  for (const tab of tabs) {
    tab.addEventListener('click', () => activateTab(tab));
    tab.addEventListener('keydown', (e) => {
      const idx = tabs.indexOf(tab);
      let next = null;
      if (e.key === 'ArrowRight') next = tabs[(idx + 1) % tabs.length];
      else if (e.key === 'ArrowLeft') next = tabs[(idx - 1 + tabs.length) % tabs.length];
      else if (e.key === 'Home') next = tabs[0];
      else if (e.key === 'End') next = tabs[tabs.length - 1];
      if (next) {
        e.preventDefault();
        next.focus();
        activateTab(next);
      }
    });
  }

  function renderRouteDropdown(qText) {
    const q = C.normalizeText(qText);
    const list = q ? catalog.filter((r) => C.normalizeText(`${r.route_no} ${r.name}`).includes(q)) : catalog;
    if (!list.length) {
      routeDropdown.innerHTML = '<div class="empty-cell">Không tìm thấy tuyến</div>';
      routeDropdown.hidden = false;
      return;
    }
    routeDropdown.innerHTML = list.slice(0, 80).map((r) => `
      <button type="button" class="dbg-route-opt" data-route-id="${r.route_id}">
        <span class="dbg-route-code">${C.escapeHtml(r.route_no)}</span>
        <span>${C.escapeHtml(r.name)}</span>
      </button>
    `).join('');
    routeDropdown.hidden = false;
  }

  function selectRoute(routeId) {
    const meta = catalog.find((r) => r.route_id === Number(routeId));
    if (!meta) return;
    currentRouteId = meta.route_id;
    currentRouteMeta = meta;
    routeInput.value = `${meta.route_no} — ${meta.name}`;
    routeDropdown.hidden = true;
    pinnedOrder = null;
    reloadRoute(true);
  }

  function setDirection(dir) {
    if (dir === currentDirection) return;
    currentDirection = dir;
    dirGoBtn.classList.toggle('active', dir === 0);
    dirBackBtn.classList.toggle('active', dir === 1);
    pinnedOrder = null;
    reloadRoute(true);
  }

  function pinStationByOrder(order, pan) {
    const st = currentStations.find((s) => s.station_order === Number(order));
    if (!st) return;
    pinnedOrder = st.station_order;
    stationSelect.value = String(pinnedOrder);
    for (const [ord, marker] of stationMarkers.entries()) {
      const isP = ord === pinnedOrder;
      marker.setIcon(C.createStationIcon(isP));
      marker.setZIndexOffset(isP ? 500 : 0);
    }
    if (pan && st.lat && st.lon) {
      map.panTo([st.lat, st.lon], { animate: true });
    }
    refreshEta();
  }

  function renderBusMarkers(vehicles) {
    const active = new Set();
    for (const v of vehicles || []) {
      active.add(v.id);
      const isLead = Boolean(leadingBusInfo && v.id === leadingBusInfo.vehicleId);
      const icon = C.createBusIcon(v, {
        isLeading: isLead,
        leadingText: isLead ? leadingBusInfo.label : '',
      });
      const ex = busMarkers.get(v.id);
      if (ex) {
        ex.setLatLng([v.lat, v.lng]);
        ex.setIcon(icon);
        ex.setZIndexOffset(isLead ? 800 : 100);
      } else {
        const m = L.marker([v.lat, v.lng], { icon, zIndexOffset: isLead ? 800 : 100 }).addTo(busLayer);
        busPopups.attach(m, v.id);
        busMarkers.set(v.id, m);
      }
    }
    for (const [id, m] of busMarkers.entries()) {
      if (!active.has(id)) {
        busLayer.removeLayer(m);
        busMarkers.delete(id);
      }
    }
    busPopups.refresh();
  }

  async function loadGeometry(gen, fitBounds) {
    shapeLayer.clearLayers();
    stationLayer.clearLayers();
    stationMarkers.clear();
    currentStations = [];
    stationSelect.innerHTML = '<option value="">Đang tải trạm...</option>';

    const [shRes, stRes] = await Promise.all([
      C.fetchJson(`/api/route-shape?route_id=${currentRouteId}&direction=${currentDirection}`),
      C.fetchJson(`/api/route-stations?route_id=${currentRouteId}&direction=${currentDirection}`),
    ]);
    if (gen !== generation) return;

    if (shRes.ok && shRes.data && shRes.data.coordinates && shRes.data.coordinates.length > 1) {
      const poly = L.polyline(shRes.data.coordinates, { color: '#38bdf8', weight: 4, opacity: 0.75 }).addTo(shapeLayer);
      if (fitBounds) map.fitBounds(poly.getBounds(), { padding: [36, 36] });
    }

    if (stRes.ok && stRes.data && stRes.data.stations) {
      currentStations = stRes.data.stations;
      stationSelect.innerHTML = '<option value="">-- Chọn trạm ghim --</option>' +
        currentStations.map((s) => `<option value="${s.station_order}">#${s.station_order + 1} ${C.escapeHtml(s.station_name)}</option>`).join('');
      for (const st of currentStations) {
        const marker = L.marker([st.lat, st.lon], {
          icon: C.createStationIcon(false),
          title: `#${st.station_order + 1} ${st.station_name}`,
        }).addTo(stationLayer);
        // Click trạm -> TỰ GHIM LUÔN, KHÔNG popup
        marker.on('click', () => pinStationByOrder(st.station_order, false));
        stationMarkers.set(st.station_order, marker);
      }
      if (currentStations.length > 0 && pinnedOrder === null) {
        const midIdx = Math.min(currentStations.length - 1, Math.floor(currentStations.length / 2));
        pinStationByOrder(currentStations[midIdx].station_order, false);
      }
    }
  }

  async function refreshEta() {
    if (pinnedOrder === null || !currentRouteId) return;
    const gen = generation;
    const res = await C.fetchJson(
      `/api/station-eta?route_id=${currentRouteId}&direction=${currentDirection}&station_order=${pinnedOrder}`
    );
    if (gen !== generation) return;

    if (!res.ok) {
      etaAlert.textContent = `Lỗi tải ETA: ${res.error}`;
      etaAlert.hidden = false;
      return;
    }

    const d = res.data;
    etaAlert.hidden = d.upstream_status !== 'upstream_error';
    if (d.upstream_status === 'upstream_error') {
      etaAlert.textContent = `Upstream error: ${d.upstream_error || d.message}`;
    }

    etaChips.innerHTML = [
      `<span class="chip ${d.upstream_status === 'ok' ? 'ok' : (d.upstream_status === 'empty' ? 'warn' : 'danger')}">BM:${C.escapeHtml(d.upstream_status)}</span>`,
      `<span class="chip ${d.timbus_status === 'ok' ? 'ok' : (d.timbus_status === 'unsupported' ? '' : 'warn')}">TB:${C.escapeHtml(d.timbus_status)}</span>`,
      `<span class="chip ${(d.incidents || []).length ? 'warn' : ''}">INC:${(d.incidents || []).length}</span>`,
      `<span class="chip">${d.poll_interval_sec}s</span>`,
      d.fallback_reason ? `<span class="chip ${d.fallback_reason === 'ok' ? 'ok' : 'warn'}">FB:${C.escapeHtml(d.fallback_reason)}</span>` : '',
    ].join('');

    const buses = d.buses || [];
    cntApproaching.textContent = String(buses.length);
    if (buses.length > 0) {
      leadingBusInfo = {
        vehicleId: buses[0].vehicle_id,
        label: `${buses[0].display_text} • ${buses[0].plate}`,
      };
    } else {
      leadingBusInfo = null;
    }
    renderBusMarkers(latestVehicles);

    if (buses.length === 0) {
      etaTbody.innerHTML = `<tr><td colspan="8" class="empty-cell">${C.escapeHtml(d.message)}</td></tr>`;
      return;
    }

    function formatPacketTiming(isTimbus, primaryIso, bmIso) {
      const nowMs = Date.now();
      const fmtOne = (label, iso) => {
        if (!iso) return null;
        const ms = Date.parse(iso);
        const hms = String(iso).length >= 19 ? String(iso).substring(11, 19) : '--:--:--';
        const age = Number.isFinite(ms) ? `${Math.max(0, Math.round((nowMs - ms) / 1000))}s` : '--';
        return `${label}: <span class="mono">${C.escapeHtml(hms)}</span> (${age})`;
      };
      const parts = [];
      if (isTimbus) {
        const tb = fmtOne('TB query', primaryIso);
        if (tb) parts.push(tb);
        const bm = fmtOne('BM thiết bị', bmIso);
        if (bm) parts.push(bm);
      } else {
        const bm = fmtOne('BM thiết bị', bmIso || primaryIso);
        if (bm) parts.push(bm);
      }
      return parts.join('<br>') || '--';
    }

    function formatSpeedWindows(w3, w5, st3, st5, fb3, fb5, macroDt) {
      const resolveState = (st, fb) => (st === 'ready' || st === 'warmup' || st === 'fallback') ? st : (fb ? 'fallback' : 'ready');
      const fmtOne = (label, val, state) => {
        const num = (val !== null && val !== undefined && Number.isFinite(Number(val)))
          ? `${Math.round(Number(val))}s`
          : '--';
        const cls = state === 'ready' ? 'ok' : (state === 'warmup' ? 'warmup' : 'warn');
        const suffix = state === 'ready' ? '' : (state === 'warmup' ? ' ấm' : ' FB');
        return `<span class="chip ${cls}" style="font-size:10.5px;padding:1px 5px">${label}:${num}${suffix}</span>`;
      };
      const parts = [
        fmtOne('3p', w3, resolveState(st3, fb3)),
        fmtOne('5p', w5, resolveState(st5, fb5)),
      ];
      if (macroDt !== null && macroDt !== undefined && Number.isFinite(Number(macroDt))) {
        parts.push(`<span class="mono" style="font-size:10.5px;opacity:.75">Δt:${Math.round(Number(macroDt))}s</span>`);
      }
      return `<div style="display:flex;flex-wrap:wrap;gap:3px;align-items:center">${parts.join('')}</div>`;
    }

    etaTbody.innerHTML = buses.map((b, idx) => {
      const sw = b.safe_window || {};
      const srcTag = b.prediction_source === 'ml_calibrated'
        ? '<span class="chip ok">ml_calibrated</span>'
        : `<span class="chip warn">${C.escapeHtml(b.fallback_reason || 'baseline')}</span>`;
      const telTag = b.telemetry_source === 'timbus'
        ? '<span class="chip ok">timbus</span>'
        : '<span class="chip warn">busmap</span>';
      const winHtml = formatSpeedWindows(
        b.speed_3m_window_sec,
        b.speed_5m_window_sec,
        b.speed_3m_status,
        b.speed_5m_status,
        b.speed_3m_fallback,
        b.speed_5m_fallback,
        null
      );
      const timeHtml = formatPacketTiming(b.telemetry_source === 'timbus', b.ping_time, b.busmap_updated_at);
      return `
        <tr class="${idx === 0 ? 'is-leading' : ''}" data-vid="${b.vehicle_id}">
          <th scope="row" class="mono">${idx === 0 ? '★ ' : ''}${C.escapeHtml(b.plate)}</th>
          <td>${C.formatDistance(b.distance_to_station_m)} (${b.stops_remaining} trạm)</td>
          <td class="mono"><strong>${Math.round(b.eta_seconds)}s</strong> (${C.escapeHtml(C.formatClock(b))})</td>
          <td class="mono">${Math.round(sw.p10_seconds || 0)}–${Math.round(sw.p90_seconds || 0)}s</td>
          <td class="mono">B:${Math.round(sw.buffer_seconds || 0)}s / +${Math.round(sw.delay_seconds || 0)}s</td>
          <td>${srcTag}</td>
          <td>${winHtml}</td>
          <td>${telTag}<div style="margin-top:2px;font-size:11px;line-height:1.35">${timeHtml}</div></td>
        </tr>
      `;
    }).join('');
  }

  function renderFleetTable(data) {
    const vehicles = data.vehicles || [];
    cntFleet.textContent = String(vehicles.length);
    liveChips.innerHTML = [
      `<span class="chip ${data.upstream_status === 'ok' ? 'ok' : (data.upstream_status === 'empty' ? 'warn' : 'danger')}">BM:${C.escapeHtml(data.upstream_status)}</span>`,
      `<span class="chip ${data.timbus_status === 'ok' ? 'ok' : (data.timbus_status === 'unsupported' ? '' : 'warn')}">TB:${C.escapeHtml(data.timbus_status)}</span>`,
      `<span class="chip">poll:${data.poll_interval_sec}s</span>`,
    ].join('');

    if (data.upstream_status === 'upstream_error') {
      liveAlert.textContent = `BusMap upstream error: ${data.upstream_error || 'unknown'}`;
      liveAlert.hidden = false;
    } else {
      liveAlert.hidden = true;
    }

    if (vehicles.length === 0) {
      fleetTbody.innerHTML = '<tr><td colspan="7" class="empty-cell">Không có xe hoạt động trên chiều này.</td></tr>';
      return;
    }

    const nowMs = Date.now();
    const fmtStamp = (label, iso) => {
      if (!iso) return null;
      const ms = Date.parse(iso);
      const hms = String(iso).length >= 19 ? String(iso).substring(11, 19) : '--:--:--';
      const age = Number.isFinite(ms) ? `${Math.max(0, Math.round((nowMs - ms) / 1000))}s` : '--';
      return `${label}: <span class="mono">${C.escapeHtml(hms)}</span> (${age})`;
    };
    fleetTbody.innerHTML = vehicles.map((v) => {
      const telTag = v.telemetry_source === 'timbus'
        ? '<span class="chip ok">timbus</span>'
        : '<span class="chip warn">busmap</span>';
      const timingLines = [];
      if (v.telemetry_source === 'timbus') {
        const tbLine = fmtStamp('TB query', v.updated_at);
        if (tbLine) timingLines.push(tbLine);
        const bmLine = fmtStamp('BM thiết bị', v.busmap_updated_at);
        if (bmLine) timingLines.push(bmLine);
      } else {
        const bmLine = fmtStamp('BM thiết bị', v.busmap_updated_at || v.updated_at);
        if (bmLine) timingLines.push(bmLine);
      }
      const rawSpd = v.raw_speed_kmh !== null && v.raw_speed_kmh !== undefined ? Number(v.raw_speed_kmh).toFixed(1) : '--';
      const resolveSt = (st, fb) => (st === 'ready' || st === 'warmup' || st === 'fallback') ? st : (fb ? 'fallback' : 'ready');
      const fmtWinChip = (label, val, st, isFb) => {
        const state = resolveSt(st, isFb);
        const num = (val !== null && val !== undefined && Number.isFinite(Number(val)))
          ? `${Math.round(Number(val))}s`
          : '--';
        const cls = state === 'ready' ? 'ok' : (state === 'warmup' ? 'warmup' : 'warn');
        const suffix = state === 'ready' ? '' : (state === 'warmup' ? ' ấm' : ' FB');
        return `<span class="chip ${cls}" style="font-size:10.5px;padding:1px 5px">${label}:${num}${suffix}</span>`;
      };
      const winDt = v.speed_window_sec !== null && v.speed_window_sec !== undefined ? `Δt:${Math.round(v.speed_window_sec)}s` : '';
      const winCell = `<div style="display:flex;flex-wrap:wrap;gap:3px;align-items:center">${fmtWinChip('3p', v.speed_3m_window_sec, v.speed_3m_status, Boolean(v.speed_3m_fallback))}${fmtWinChip('5p', v.speed_5m_window_sec, v.speed_5m_status, Boolean(v.speed_5m_fallback))}${winDt ? `<span class="mono" style="font-size:10.5px;opacity:.75">${winDt}</span>` : ''}</div>`;
      return `
        <tr data-vid="${v.id}">
          <th scope="row" class="mono">${C.escapeHtml(v.plate)}</th>
          <td>${telTag}</td>
          <td style="font-size:11px;line-height:1.35">${timingLines.join('<br>') || '--'}</td>
          <td class="mono">${Number(v.speed_kmh || 0).toFixed(1)} km/h</td>
          <td class="mono">${rawSpd} km/h</td>
          <td>${winCell}</td>
          <td class="mono">${v.current_station_id || '-'} &rarr; ${v.next_station_id || '-'}</td>
        </tr>
      `;
    }).join('');
  }

  function incidentPolylines(inc) {
    if (Array.isArray(inc.polylines) && inc.polylines.length) return inc.polylines;
    const coords = inc.coordinates;
    const gtype = String(inc.geometry_type || '').toLowerCase();
    const toPts = (seq) => (Array.isArray(seq) ? seq.filter((p) => Array.isArray(p) && p.length >= 2)
      .map((p) => [Number(p[1]), Number(p[0])]).filter((p) => Number.isFinite(p[0]) && Number.isFinite(p[1])) : []);
    if (!Array.isArray(coords) || !coords.length) return [];
    if (!Array.isArray(coords[0])) return toPts([coords]).length ? [toPts([coords])] : [];
    if (gtype === 'multilinestring' || (Array.isArray(coords[0]) && Array.isArray(coords[0][0]))) {
      return coords.map(toPts).filter((pts) => pts.length);
    }
    const pts = toPts(coords);
    return pts.length ? [pts] : [];
  }

  function showIncidentDetail(inc) {
    const detail = document.getElementById('dbgIncidentDetail');
    if (!detail) return;
    detail.textContent = JSON.stringify(inc, null, 2);
    detail.hidden = false;
  }

  function renderIncidents(incidents, meta, isGlobal) {
    const list = Array.isArray(incidents) ? incidents : [];
    const info = meta || {};
    const fetchedText = info.fetched_at
      ? (String(info.fetched_at).length >= 19 ? String(info.fetched_at).substring(11, 19) : String(info.fetched_at))
      : '--';
    cntIncidents.textContent = String(list.length);
    const scopeText = isGlobal ? 'TOÀN MẠNG' : 'TUYẾN ĐANG CHỌN';
    const stateText = info.source_available === false ? 'CHƯA CÓ SNAPSHOT'
      : (info.stale ? 'STALE' : 'LIVE');
    incidentsChips.innerHTML = [
      `<span class="chip">${scopeText}</span>`,
      `<span class="chip ${list.length ? 'warn' : ''}">SỰ CỐ: ${list.length}</span>`,
      `<span class="chip">FETCHED: ${C.escapeHtml(fetchedText)}</span>`,
      `<span class="chip ${info.stale ? 'danger' : ''}">${stateText}${info.age_seconds != null ? ` · ${info.age_seconds}s` : ''}</span>`,
    ].join('');
    const metaEl = document.getElementById('dbgIncidentMeta');
    if (metaEl) metaEl.textContent = isGlobal ? 'Snapshot gốc, không lọc tuyến' : 'Sự cố chiếu lên tuyến/chiều đang chọn';

    incidentLayer.clearLayers();
    incidentLayersByKey.clear();
    const detail = document.getElementById('dbgIncidentDetail');
    if (detail) detail.hidden = true;

    if (!list.length) {
      const msg = info.source_available === false
        ? 'Chưa có snapshot sự cố TomTom.'
        : (isGlobal ? 'Snapshot hiện không có sự cố nào.' : 'Không có sự cố TomTom nào trên tuyến/chiều này.');
      incidentsTbody.innerHTML = `<tr><td colspan="6" class="empty-cell">${msg}</td></tr>`;
      return;
    }

    const magColor = (mag) => (mag >= 3 ? '#ef4444' : (mag === 2 ? '#f97316' : '#eab308'));
    const magLabel = (mag) => (mag >= 3 ? 'Nặng (3+)' : (mag === 2 ? 'Trung bình (2)' : (mag === 1 ? 'Nhẹ (1)' : 'Khác (0)')));

    incidentsTbody.innerHTML = list.map((inc, idx) => {
      const key = `${inc.incident_id || 'inc'}-${idx}`;
      const color = magColor(Number(inc.magnitude_of_delay || 0));
      const delaySec = Math.round(Number(inc.delay_seconds || 0));
      const lenM = Math.round(Number(inc.length_meters || 0));
      const hasRange = inc.s_min_m !== null && inc.s_min_m !== undefined && inc.s_max_m !== null && inc.s_max_m !== undefined;
      const locText = hasRange
        ? `${Math.round(Number(inc.s_min_m))} – ${Math.round(Number(inc.s_max_m))} m`
        : (Array.isArray(inc.coordinates) && inc.coordinates.length ? 'Ngoài tuyến / tọa độ gốc' : 'Không có hình học');
      const popupHtml = `<div style="min-width:210px;font-size:12px;line-height:1.45">
          <strong>${C.escapeHtml(inc.description || 'Sự cố giao thông')}</strong><br>
          <span>ID: <code>${C.escapeHtml(inc.incident_id || '--')}</code> | Cat: <b>${Number(inc.icon_category || 0)}</b></span><br>
          <span>Mức độ: <b>${C.escapeHtml(magLabel(Number(inc.magnitude_of_delay || 0)))}</b></span><br>
          <span>Trễ: <b>${delaySec}s</b> | Dài: <b>${lenM}m</b></span><br>
          <span>Vị trí: <b>${C.escapeHtml(locText)}</b></span>
        </div>`;

      let focusLayer = null;
      for (const pts of incidentPolylines(inc)) {
        if (!Array.isArray(pts) || !pts.length) continue;
        const layer = pts.length === 1
          ? L.circleMarker(pts[0], { radius: 8, color, fillColor: color, fillOpacity: 0.85, weight: 2 })
          : L.polyline(pts, { color, weight: 6, opacity: 0.9, lineCap: 'round' });
        layer.bindPopup(popupHtml);
        layer.on('click', () => showIncidentDetail(inc));
        layer.addTo(incidentLayer);
        if (!focusLayer) focusLayer = layer;
      }
      if (focusLayer) incidentLayersByKey.set(key, focusLayer);

      return `<tr data-inc-key="${C.escapeHtml(key)}" data-inc-idx="${idx}">
          <td class="mono">${C.escapeHtml(inc.incident_id || '--')}<br><span style="opacity:.7">cat:${Number(inc.icon_category || 0)}</span></td>
          <td>${C.escapeHtml(inc.description || 'Sự cố giao thông')}</td>
          <td><span class="chip ${Number(inc.magnitude_of_delay || 0) >= 3 ? 'danger' : 'warn'}">${C.escapeHtml(magLabel(Number(inc.magnitude_of_delay || 0)))}</span></td>
          <td class="mono">${delaySec}s</td>
          <td class="mono">${lenM}m</td>
          <td class="mono">${C.escapeHtml(locText)}</td>
        </tr>`;
    }).join('');
    incidentsTbody._incidentList = list;
  }

  async function refreshGlobalIncidents() {
    const token = ++incidentToken;
    const res = await C.fetchJson('/api/debug/incidents');
    if (token !== incidentToken || incidentScope !== 'global') return;
    if (!res.ok) {
      globalIncidentSnapshot = null;
      cntIncidents.textContent = '0';
      incidentsChips.innerHTML = `<span class="chip danger">LỖI: ${C.escapeHtml(res.error)}</span>`;
      incidentsTbody.innerHTML = '<tr><td colspan="6" class="empty-cell">Không tải được snapshot sự cố.</td></tr>';
      incidentLayer.clearLayers();
      return;
    }
    globalIncidentSnapshot = res.data;
    renderIncidents(res.data.incidents || [], res.data, true);
  }

  function fitIncidentLayers() {
    const layers = incidentLayer.getLayers();
    if (!layers.length) return;
    const bounds = L.latLngBounds([]);
    for (const layer of layers) {
      if (typeof layer.getBounds === 'function') bounds.extend(layer.getBounds());
      else if (typeof layer.getLatLng === 'function') bounds.extend(layer.getLatLng());
    }
    if (bounds.isValid()) map.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
  }

  incidentsTbody.addEventListener('click', (e) => {
    const tr = e.target.closest('tr[data-inc-key]');
    if (!tr) return;
    const list = incidentsTbody._incidentList || [];
    const idx = Number(tr.dataset.incIdx);
    if (Number.isInteger(idx) && list[idx]) showIncidentDetail(list[idx]);
    const layer = incidentLayersByKey.get(tr.dataset.incKey);
    if (!layer) return;
    if (typeof layer.getBounds === 'function') map.fitBounds(layer.getBounds(), { padding: [50, 50], maxZoom: 16 });
    else if (typeof layer.getLatLng === 'function') map.setView(layer.getLatLng(), Math.max(map.getZoom(), 15));
    layer.openPopup();
  });

  async function refreshHealth() {
    const res = await C.fetchJson('/api/health');
    if (!res.ok) {
      healthBadge.classList.add('is-degraded');
      healthText.textContent = `HEALTH ERR (${res.error})`;
      return;
    }
    const h = res.data;
    const srv = h.serving || {};
    const model = srv.model || {};
    const ds = model.dataset || {};
    const rowsSplit = ds.rows_by_split || {};
    const tm = ds.test_metrics || {};
    const pol = h.poller || {};
    const pCounts = pol.counts || {};
    const pInc = pol.incidents || {};
    const routeHealth = Array.isArray(pol.route_health) ? pol.route_health : [];

    const fmtSpan = (a, b) => (a && b ? `${a} → ${b}` : (a || b || '--'));
    const fmtCount = (n) => {
      if (n === null || n === undefined || !Number.isFinite(Number(n))) return '';
      const v = Number(n);
      if (v >= 1e6) return ` (${(v / 1e6).toFixed(2)}M)`;
      if (v >= 1e3) return ` (${(v / 1e3).toFixed(1)}K)`;
      return ` (${v})`;
    };
    const fmtTriplet = (obj) => {
      if (!obj || obj.avg === null || obj.avg === undefined) return '--';
      return `${Math.round(obj.min)} / ${Math.round(obj.avg)} / ${Math.round(obj.max)}s`;
    };

    const degraded = !h.healthy || !h.model_available;
    const relId = h.release_id ? String(h.release_id) : '';
    const relShort = relId ? (relId.length > 12 ? `${relId.slice(0, 12)}…` : relId) : '--';
    const releaseLabel = h.release_mode ? `${relShort} (${h.release_mode})` : relShort;
    const testMetricText = (tm.model_mae !== null && tm.model_mae !== undefined)
      ? `MAE ${tm.model_mae}s / ${tm.baseline_mae ?? '--'}s${tm.gain_pct !== null && tm.gain_pct !== undefined ? ` (-${tm.gain_pct}%)` : ''} · P90 ${tm.model_p90_ae ?? '--'}s`
      : '--';

    healthBadge.classList.toggle('is-degraded', degraded);
    healthText.textContent = `${String(h.status || '').toUpperCase()} | Model ${h.model_available ? 'OK' : 'OFF'}`;

    const fmtMaturity = (r, w, f, total) => {
      const rr = Number(r ?? 0);
      const ww = Number(w ?? 0);
      const ff = Number(f ?? Math.max(0, Number(total ?? 0) - rr - ww));
      return `<span style="opacity:.8">(${rr}/${ww}/${ff})</span>`;
    };

    const routeRowsHtml = routeHealth.length
      ? routeHealth.map((r) => `
          <tr>
            <th scope="row" class="mono">${C.escapeHtml(r.route_code || String(r.route_id))}</th>
            <td class="mono">${r.active_vehicles ?? 0}</td>
            <td class="mono">${fmtTriplet(r.newest_device_age_sec)}</td>
            <td class="mono">${fmtTriplet(r.newest_crawl_age_sec)}</td>
            <td class="mono">${fmtTriplet(r.window_3m_span_sec)} ${fmtMaturity(r.ready_3m, r.warmup_3m, r.fallback_3m, r.active_vehicles)}</td>
            <td class="mono">${fmtTriplet(r.window_5m_span_sec)} ${fmtMaturity(r.ready_5m, r.warmup_5m, r.fallback_5m, r.active_vehicles)}</td>
            <td class="mono">${r.timbus_queries_cycle ?? 0}/${r.timbus_recovered_cycle ?? 0} <span style="opacity:.7">(Σ ${r.timbus_queries_total ?? 0}/${r.timbus_recovered_total ?? 0})</span></td>
          </tr>
        `).join('')
      : '<tr><td colspan="7" class="empty-cell">Chưa có dữ liệu chu kỳ Speed Layer (đợi chu kỳ quét đầu tiên hoặc bật Speed Worker).</td></tr>';

    systemGrid.innerHTML = `
      <div class="sys-card">
        <h3>Dịch vụ Serving &amp; Tập dữ liệu</h3>
        <div class="kv-grid">
          <span class="kv-k">Trạng thái</span><span class="kv-v">${C.escapeHtml(h.status || 'unknown')} · ${(srv.baseline_routes || []).length} tuyến</span>
          <span class="kv-k">Release</span><span class="kv-v" title="${C.escapeHtml(relId)}">${C.escapeHtml(releaseLabel)}</span>
          <span class="kv-k">Tập Fit (Baseline)</span><span class="kv-v">${C.escapeHtml(fmtSpan(ds.fit_start, ds.fit_end || h.batch_fit_end_date))}</span>
          <span class="kv-k">Tập Train</span><span class="kv-v">${C.escapeHtml(fmtSpan(ds.train_start, ds.train_end))}${C.escapeHtml(fmtCount(rowsSplit.train))}</span>
          <span class="kv-k">Tập Valid</span><span class="kv-v">${C.escapeHtml(fmtSpan(ds.validation_start, ds.validation_end))}${C.escapeHtml(fmtCount(rowsSplit.validation))}</span>
          <span class="kv-k">Tập Test</span><span class="kv-v">${C.escapeHtml(fmtSpan(ds.test_start, ds.test_end))}${C.escapeHtml(fmtCount(rowsSplit.test))}</span>
          <span class="kv-k">Đánh giá Test (ML / Base)</span><span class="kv-v">${C.escapeHtml(testMetricText)}</span>
        </div>
      </div>
      <div class="sys-card">
        <h3>Speed Layer Poller</h3>
        <div class="kv-grid">
          <span class="kv-k">Trạng thái / Chế độ</span><span class="kv-v">${C.escapeHtml(pol.status || 'unknown')} (${C.escapeHtml(pol.mode || '--')})</span>
          <span class="kv-k">Chu kỳ / Thời lượng</span><span class="kv-v">#${pol.cycle_count ?? 0} · ${pol.last_cycle_duration_sec !== null && pol.last_cycle_duration_sec !== undefined ? `${pol.last_cycle_duration_sec}s` : '--'} (age ${pol.last_cycle_age_sec !== null && pol.last_cycle_age_sec !== undefined ? `${pol.last_cycle_age_sec}s` : '--'})</span>
          <span class="kv-k">BusMap OK / Err</span><span class="kv-v">${pCounts.busmap_ok ?? 0} / ${pCounts.busmap_error ?? 0}</span>
          <span class="kv-k">TimBus trám (Query / Rec)</span><span class="kv-v">${pCounts.timbus_queries ?? 0} / ${pCounts.recovered_live ?? 0}</span>
          <span class="kv-k">Gap / Parked / Err</span><span class="kv-v">${pCounts.on_corridor_gap ?? 0} / ${pCounts.parked_skip ?? 0} / ${pCounts.upstream_error ?? 0}</span>
          <span class="kv-k">Circuit Breaker</span><span class="kv-v">${C.escapeHtml(pol.circuit_state || '--')}${pol.circuit_remaining_sec ? ` (${pol.circuit_remaining_sec}s)` : ''}</span>
          <span class="kv-k">TomTom Incidents</span><span class="kv-v">${pInc.error ? `ERR` : `${pInc.count ?? 0} (${pInc.fetched_at ? String(pInc.fetched_at).substring(11, 19) : '--'})`}</span>
        </div>
      </div>
      <div class="sys-card sys-card-full">
        <h3>Sức khỏe truy vấn theo tuyến (Speed Layer)</h3>
        <div class="sys-sub">Các cột tuổi bản ghi &amp; độ chín vận tốc theo định dạng <code>min / avg / max</code> (giây). Trong ngoặc ở cột 3p (≥150s) / 5p (≥270s) là <code>chín / đang ấm / fallback</code>.</div>
        <div tabindex="0" role="region" aria-label="Bảng sức khỏe truy vấn theo tuyến" class="table-wrapper" style="max-height:260px">
          <table>
            <thead>
              <tr>
                <th scope="col">Tuyến</th>
                <th scope="col">Xe</th>
                <th scope="col">Tuổi thiết bị (min/avg/max)</th>
                <th scope="col">Tuổi crawl (min/avg/max)</th>
                <th scope="col">Độ chín 3p (min/avg/max)</th>
                <th scope="col">Độ chín 5p (min/avg/max)</th>
                <th scope="col">TimBus trám (vòng / tổng)</th>
              </tr>
            </thead>
            <tbody>${routeRowsHtml}</tbody>
          </table>
        </div>
      </div>`;
  }

  async function pollAll(force = false) {
    if ((isPolling && !force) || isPaused) return;
    isPolling = true;
    const gen = generation;
    try {
      const tasks = [refreshHealth()];
      if (currentRouteId) {
        tasks.push(C.fetchJson(`/api/live-vehicles?route_id=${currentRouteId}&direction=${currentDirection}`));
      }
      const results = await Promise.all(tasks);
      if (gen !== generation) return;
      const liveRes = currentRouteId ? results[1] : null;
      if (liveRes) {
        if (!liveRes.ok) {
          liveAlert.textContent = `Lỗi tải live-vehicles: ${liveRes.error}`;
          liveAlert.hidden = false;
        } else {
          const d = liveRes.data;
          syncPollInterval(Boolean(d.timbus_supported), d.poll_interval_sec);
          latestVehicles = d.vehicles || [];
          routeIncidents = d.incidents || [];
          routeIncidentFetchedAt = d.incidents_fetched_at || null;
          renderFleetTable(d);
          renderBusMarkers(latestVehicles);
          if (incidentScope === 'route') {
            renderIncidents(routeIncidents, { fetched_at: routeIncidentFetchedAt, source_available: true }, false);
          }
          if (pinnedOrder !== null) refreshEta();
        }
      } else if (incidentScope === 'route') {
        renderIncidents([], { fetched_at: null, source_available: false }, false);
      }
      if (incidentScope === 'global') await refreshGlobalIncidents();
      resetCountdown();
    } finally {
      if (gen === generation) isPolling = false;
    }
  }

  function syncPollInterval(supportsFast, serverSec) {
    const targetMs = (supportsFast || serverSec === 5) ? TIMBUS_POLL_MS : DEFAULT_POLL_MS;
    if (targetMs !== activePollMs) {
      activePollMs = targetMs;
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = setInterval(pollAll, activePollMs);
      }
    }
  }

  function resetCountdown() {
    countdownSec = Math.floor(activePollMs / 1000);
    countdownEl.textContent = `${countdownSec}s`;
  }

  function startTimers() {
    if (pollTimer) clearInterval(pollTimer);
    if (countdownTimer) clearInterval(countdownTimer);
    pollTimer = setInterval(pollAll, activePollMs);
    countdownTimer = setInterval(() => {
      if (!isPaused && countdownSec > 1) {
        countdownSec -= 1;
        countdownEl.textContent = `${countdownSec}s`;
      }
    }, 1000);
  }

  async function reloadRoute(fitBounds) {
    generation += 1;
    const gen = generation;
    busPopups.close();
    busLayer.clearLayers();
    busMarkers.clear();
    latestVehicles = [];
    leadingBusInfo = null;
    await loadGeometry(gen, fitBounds);
    if (gen !== generation) return;
    await pollAll(true);
    startTimers();
  }

  function focusVehicleOnMap(vid) {
    const v = latestVehicles.find((item) => item.id === Number(vid));
    if (v) map.setView([v.lat, v.lng], Math.max(map.getZoom(), 15), { animate: true });
  }

  routeInput.addEventListener('focus', () => {
    routeInput.select();
    renderRouteDropdown('');
  });
  routeInput.addEventListener('input', () => renderRouteDropdown(routeInput.value));
  routeDropdown.addEventListener('click', (e) => {
    const btn = e.target.closest('.dbg-route-opt');
    if (btn) selectRoute(btn.dataset.routeId);
  });
  document.addEventListener('click', (e) => {
    if (!e.target.closest('#dbgRouteCombobox')) routeDropdown.hidden = true;
  });

  dirGoBtn.addEventListener('click', () => setDirection(0));
  dirBackBtn.addEventListener('click', () => setDirection(1));
  stationSelect.addEventListener('change', () => {
    if (stationSelect.value !== '') pinStationByOrder(stationSelect.value, true);
  });
  refreshBtn.addEventListener('click', () => {
    const wasPaused = isPaused;
    isPaused = false;
    pollAll().finally(() => { isPaused = wasPaused; });
  });
  document.querySelectorAll('input[name="dbgIncidentScope"]').forEach((el) => {
    el.addEventListener('change', () => {
      if (!el.checked) return;
      incidentScope = el.value;
      incidentToken += 1;
      if (incidentScope === 'global') {
        refreshGlobalIncidents();
      } else {
        renderIncidents(routeIncidents, { fetched_at: routeIncidentFetchedAt, source_available: Boolean(currentRouteId) }, false);
      }
    });
  });
  const fitIncidentBtn = document.getElementById('dbgIncidentFit');
  if (fitIncidentBtn) fitIncidentBtn.addEventListener('click', fitIncidentLayers);
  pauseBtn.addEventListener('click', () => {
    isPaused = !isPaused;
    pauseBtn.textContent = isPaused ? 'Tiếp tục' : 'Tạm dừng';
  });

  etaTbody.addEventListener('click', (e) => {
    const tr = e.target.closest('tr[data-vid]');
    if (tr) focusVehicleOnMap(tr.dataset.vid);
  });
  fleetTbody.addEventListener('click', (e) => {
    const tr = e.target.closest('tr[data-vid]');
    if (tr) focusVehicleOnMap(tr.dataset.vid);
  });

  if (splitterEl && workspaceEl) {
    let dragging = false;
    splitterEl.addEventListener('pointerdown', (e) => {
      dragging = true;
      splitterEl.classList.add('is-dragging');
      splitterEl.setPointerCapture(e.pointerId);
      e.preventDefault();
    });
    splitterEl.addEventListener('pointermove', (e) => {
      if (!dragging) return;
      const rect = workspaceEl.getBoundingClientRect();
      if (rect.width <= 0) return;
      const pct = Math.max(22, Math.min(72, ((e.clientX - rect.left) / rect.width) * 100));
      workspaceEl.style.setProperty('--map-col', `${pct.toFixed(1)}%`);
      map.invalidateSize();
    });
    const stopSplit = () => {
      if (!dragging) return;
      dragging = false;
      splitterEl.classList.remove('is-dragging');
      map.invalidateSize();
    };
    splitterEl.addEventListener('pointerup', stopSplit);
    splitterEl.addEventListener('pointercancel', stopSplit);
  }

  (async function init() {
    const res = await C.fetchJson('/api/routes');
    if (!res.ok || !Array.isArray(res.data) || !res.data.length) {
      healthBadge.classList.add('is-degraded');
      healthText.textContent = `ROUTES ERR (${res.error || 'empty'})`;
      return;
    }
    catalog = res.data;
    const preferred = catalog.find((r) => r.route_no === '32') || catalog[0];
    selectRoute(preferred.route_id);
  })();
})();
