/* BeDuyAI — Giao diện Dashboard & Góc của con (dist/app.js)
 * Tích hợp API FastAPI thật (main.py) cho các nhiệm vụ của Duy trong Checklist:
 *   T1-21: Tổ chức code 4 phần + sơ đồ thao tác
 *   T1-22: Tách bạch dữ liệu giả (window.BeDuyData) với dữ liệu API thật
 *   T2-21: Nối đăng nhập, quota (GET/PUT /policy), tên miền chặn & hiển thị lỗi HTTP (401/403/409/422/offline)
 *   T2-22: Hiển thị báo cáo & biểu đồ từ sự kiện thật (GET /events, POST /events)
 *   T3-21: Lịch tuần, duyệt yêu cầu thêm giờ, trạng thái thiết bị online/offline
 *   T3-22: Báo cáo xuất CSV/JSON, nhật ký kiểm toán thật (GET /audit), luồng xóa dữ liệu 2 bước
 */
(() => {
  'use strict';

  const STORAGE = 'beduyai-prototype-v1';
  const SCHEDULE_STORAGE = 'beduyai-schedule-draft-v1';
  const initial = () => structuredClone(window.BeDuyData);

  let state;
  try { state = JSON.parse(localStorage.getItem(STORAGE)) || initial(); } catch { state = initial(); }
  if (state.version !== 1 || !Array.isArray(state.children)) state = initial();
  state.children.forEach(prepareChild);

  // Trạng thái kết nối máy chủ FastAPI thật (tách bạch khỏi dữ liệu giả)
  const server = {
    checked: false,
    healthOk: null,
    authenticated: false,
    email: '',
    role: 'parent',
    bannerError: '',
    policy: { policy_version: 0, daily_limit_minutes: 120, blocked_domains: [] },
    devices: [],
    events: [],
    audit: [],
    childAccounts: [],
    childToday: null,
    childAudit: [],
  };

  let route = (location.hash.slice(1) || 'home').replace(/^settings$/, 'account');
  let authTab = 'login';
  let menuOpen = false, demoOpen = false, chartPeriod = 'week', reportPeriod = 'week';
  let appFilter = '', domainFilter = '', requestFilter = 'all';
  let eventTypeFilter = '', eventDeviceFilter = '';
  let pairing = null, pairingTimer = null, toastTimer;
  let motionPaused = false;
  try { motionPaused = localStorage.getItem('beduyai-motion') === 'paused'; } catch { /* bỏ qua */ }

  const $ = (s, root = document) => root.querySelector(s);
  const $$ = (s, root = document) => [...root.querySelectorAll(s)];
  const esc = value => String(value ?? '').replace(/[&<>"']/g, s => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[s]));
  const uid = () => (globalThis.crypto?.randomUUID?.() || Date.now() + '-' + Math.random().toString(36).slice(2));

  const EVENT_LABELS = {
    app_start: 'Mở ứng dụng',
    app_stop: 'Đóng ứng dụng',
    domain_query: 'Truy cập tên miền',
    blocked_app: 'Chặn ứng dụng',
    blocked_domain: 'Chặn tên miền',
    quota_warning: 'Sắp hết giờ',
    locked: 'Đã khóa máy',
    unlock_request: 'Xin thêm giờ',
    override_granted: 'Cho thêm giờ',
  };

  const AUDIT_LABELS = {
    login: 'Đăng nhập tài khoản phụ huynh',
    device_added: 'Gán thiết bị mới',
    device_removed: 'Thu hồi thiết bị',
    pairing_code_created: 'Tạo mã ghép đôi thiết bị',
    device_paired: 'Ghép đôi thiết bị thành công',
    policy_updated: 'Cập nhật chính sách & quota',
    events_deleted: 'Xóa lịch sử sự kiện',
    child_account_created: 'Tạo tài khoản cho con',
    child_account_removed: 'Xóa tài khoản của con',
  };

  const child = () => state.children.find(c => c.id === state.selected) || state.children[0];
  const device = (c = child()) => c.devices.find(d => d.id === c.selectedDevice) || c.devices[0];

  const isToday = (ts) => {
    const d = new Date(ts);
    return !isNaN(d) && d.toDateString() === new Date().toDateString();
  };

  const fmtTime = (ts) => {
    const d = new Date(ts);
    if (isNaN(d)) return esc(ts);
    return d.toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh', hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' });
  };

  const used = (c = child()) => {
    if (server.authenticated) {
      const sec = server.events
        .filter(e => isToday(e.ts) && e.type !== 'override_granted' && (e.duration_sec || 0) > 0)
        .reduce((sum, e) => sum + (e.duration_sec || 0), 0);
      return Math.round(sec / 60);
    }
    return c.erased ? 0 : c.used;
  };

  // Giờ được cộng thêm hôm nay = tổng duration_sec của các sự kiện override_granted trong ngày (từ GET /events)
  const serverBonus = () => Math.round(
    server.events
      .filter(e => e.type === 'override_granted' && isToday(e.ts))
      .reduce((sum, e) => sum + (e.duration_sec || 0), 0) / 60
  );

  const quota = (c = child()) => {
    if (server.authenticated) {
      return server.policy.daily_limit_minutes + serverBonus();
    }
    return (state.scenario === 'weekend' ? c.weekend : c.quota) + (c.bonus || 0);
  };

  const remaining = (c = child()) => Math.max(0, quota(c) - used(c));
  const save = () => { try { localStorage.setItem(STORAGE, JSON.stringify(state)); } catch { toast('Trình duyệt không cho lưu dữ liệu cục bộ.'); } };
  function serverRequests() {
    const evs = [...server.events].sort((a, b) => (a.id || 0) - (b.id || 0));
    const list = [];
    evs.forEach(e => {
      if (e.type === 'unlock_request') {
        list.push({ ...e, handled: false });
      } else if (e.type === 'override_granted') {
        const match = [...list].reverse().find(r => !r.handled && r.device_id === e.device_id);
        if (match) match.handled = true;
      }
    });
    return list.reverse();
  }

  const pending = (c = child()) => {
    if (server.authenticated) {
      return serverRequests().filter(r => !r.handled);
    }
    return state.requests.filter(r => r.child === c.id && r.status === 'pending');
  };
  const nowLabel = () => new Date().toLocaleString('vi-VN', { timeZone: 'Asia/Ho_Chi_Minh' });

  const names = {
    dashboard: 'Tổng quan',
    profiles: 'Hồ sơ & thiết bị',
    schedule: 'Thời gian & lịch tuần',
    apps: 'Ứng dụng',
    web: 'Lọc website',
    requests: 'Yêu cầu',
    reports: 'Báo cáo',
    audit: 'Nhật ký thay đổi',
    privacy: 'Quyền riêng tư',
    account: 'Tài khoản',
    requirements: 'Bản đồ yêu cầu',
    admin: 'Quản trị hệ thống',
  };

  const paths = {
    home: 'M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z',
    users: 'M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2M16 3a4 4 0 0 1 0 8M22 21v-2a4 4 0 0 0-3-3M13 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
    calendar: 'M4 5h16v16H4ZM16 3v4M8 3v4M4 10h16M8 14h2M14 14h2M8 18h2',
    grid: 'M3 3h7v7H3ZM14 3h7v7h-7ZM3 14h7v7H3ZM14 14h7v7h-7Z',
    shield: 'M12 3 3 7v6c0 4 9 9 9 9s9-5 9-9V7ZM8 12l3 3 5-6',
    message: 'M21 15a3 3 0 0 1-3 3H8l-5 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2ZM7 8h10M7 12h6',
    chart: 'M4 20V10M10 20V4M16 20v-7M22 20V7',
    history: 'M3 11a9 9 0 1 1 2 7M3 4v7h7M12 7v6l4 2',
    lock: 'M5 11h14v10H5ZM8 11V7a4 4 0 0 1 8 0v4M12 15v2',
    unlock: 'M5 11h14v10H5ZM8 11V7a4 4 0 0 1 8-1M12 15v2',
    clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M12 7v5l3 2',
    monitor: 'M3 4h18v13H3ZM8 21h8M12 17v4',
    arrow: 'M4 12h16M14 6l6 6-6 6', plus: 'M12 4v16M4 12h16',
    book: 'M12 5v16M3 4q5-2 9 1 4-3 9-1v15q-5-2-9 2-4-4-9-2Z',
    sun: 'M12 3v2M12 19v2M3 12h2M19 12h2M5 5l2 2M17 17l2 2M5 19l2-2M17 7l2-2M16 12a4 4 0 1 1-8 0 4 4 0 0 1 8 0',
    game: 'M7 7h10q4 0 5 11 0 3-4 1l-3-3H9l-3 3q-4 2-4-1Q3 7 7 7ZM7 10v5M4.5 12.5h5M16 11h.01M19 14h.01',
    bell: 'M4 18h16l-2-4V9a6 6 0 0 0-12 0v5ZM10 21h4',
    check: 'M5 12l4 4L19 6', close: 'M6 6l12 12M6 18 18 6',
    chevron: 'm9 5 7 7-7 7', menu: 'M3 6h18M3 12h18M3 18h18',
    download: 'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
    globe: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0M3 12h18M12 3q8 9 0 18-8-9 0-18',
    heart: 'M12 21 3 12C-2 4 7-1 12 6c5-7 14-2 9 6Z',
    settings: 'M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8M9 3l-1 3-3 1-2 4 2 2-1 4 4 3 3-1 3 2 4-2v-4l3-2-1-5-4-1-1-3Z',
    logOut: 'M9 3H3v18h6M10 12h12m-5-5 5 5-5 5', eye: 'M2 12q10-15 20 0-10 15-20 0M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
    trash: 'M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7',
    wifi: 'M2 8q10-9 20 0M5 12q7-6 14 0M8 16q4-3 8 0M12 20h.01',
    pencil: 'M3 21l1-6L17 2l5 5L9 20ZM14 5l5 5', pause: 'M7 4h3v16H7ZM14 4h3v16h-3Z',
  };

  const icon = (name, cls = '') => `<svg class="icon ${cls}" viewBox="0 0 24 24" aria-hidden="true"><path d="${paths[name] || paths.sun}"/></svg>`;
  const logo = () => `<a href="#home" class="logo" aria-label="BeDuyAI, trang giới thiệu"><img class="sun-logo" src="assets/sun.svg" alt=""><span>BeDuy<em>AI</em></span></a>`;
  const art = cls => `<img class="hero-art ${cls || ''}" src="assets/family.png" alt="Gia đình cùng vẽ tranh và vui chơi trên tấm thảm picnic">`;
  const badge = (text, color = '') => `<span class="badge ${color}">${esc(text)}</span>`;
  const toggle = (on, action, index, label) => `<button type="button" class="toggle" role="switch" aria-checked="${!!on}" aria-label="${esc(label)}" data-action="${action}" data-index="${index}"></button>`;

  /* =================================================================
   * 0. TẦNG GIAO TIẾP API FASTAPI & XỬ LÝ LỖI (T2-21)
   * ================================================================= */
  function parseApiError(status, data) {
    const detail = data?.detail;
    if (Array.isArray(detail) && detail.length > 0) {
      const parts = detail.map((item) => {
        const field = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : '';
        return field ? `${field}: ${item.msg}` : item.msg;
      });
      return `Lỗi dữ liệu (HTTP 422): ${parts.join('; ')}`;
    }
    if (typeof detail === 'string' && detail) return `${detail} (HTTP ${status})`;
    if (status === 401) return 'Chưa đăng nhập hoặc phiên đã hết hạn (HTTP 401).';
    if (status === 403) return 'Không có quyền thao tác trên thiết bị này (HTTP 403).';
    if (status === 409) return 'Dữ liệu đã tồn tại / bị trùng (HTTP 409).';
    if (status >= 500) return `Máy chủ gặp lỗi (HTTP ${status}).`;
    return `Yêu cầu thất bại (HTTP ${status}).`;
  }

  function csrfToken() {
    const m = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : '';
  }

  async function api(path, options = {}) {
    let res;
    try {
      const { headers = {}, ...rest } = options;
      res = await fetch(path, {
        credentials: 'same-origin',
        ...rest,
        headers: { 'Content-Type': 'application/json', 'X-CSRF-Token': csrfToken(), ...headers },
      });
    } catch {
      server.healthOk = false;
      const err = new Error('Không kết nối được tới máy chủ FastAPI. Hãy kiểm tra uvicorn đang chạy.');
      err.status = 0;
      throw err;
    }

    let data = null;
    try { data = await res.json(); } catch { /* không có JSON */ }

    if (!res.ok) {
      const msg = parseApiError(res.status, data);
      const err = new Error(msg);
      err.status = res.status;
      if (res.status === 401 && path !== '/login' && path !== '/register' && path !== '/me') {
        server.authenticated = false;
        server.email = '';
        server.bannerError = msg;
      }
      throw err;
    }
    server.healthOk = true;
    return data;
  }

  async function syncFromServer(shouldRender = true) {
    try {
      await api('/health');
    } catch (err) {
      server.checked = true;
      server.bannerError = err.message;
      if (shouldRender) render();
      return;
    }

    try {
      const me = await api('/me');
      server.authenticated = true;
      server.email = me.email;
      server.role = me.role || 'parent';
      server.bannerError = '';
      if (server.role === 'child') {
        const [today, cAudit] = await Promise.all([
          api('/child/today'),
          api('/child/audit'),
        ]);
        server.childToday = today;
        server.childAudit = cAudit;
        if (!['child', 'child-report', 'child-audit', 'about', 'login'].includes(route)) {
          route = 'child';
          location.hash = 'child';
        }
      } else {
        const [policy, devices, events, auditRows, childAccounts] = await Promise.all([
          api('/policy'),
          api('/devices'),
          api('/events'),
          api('/audit'),
          api('/child-accounts'),
        ]);
        server.policy = policy;
        server.devices = devices;
        server.events = events;
        server.audit = auditRows;
        server.childAccounts = childAccounts;
        syncPolicyIntoLocalPreview();
      }
    } catch (err) {
      if (err.status === 401) {
        server.authenticated = false;
        server.email = '';
        server.role = 'parent';
      } else {
        server.bannerError = err.message;
      }
    } finally {
      server.checked = true;
      if (shouldRender) render();
    }
  }

  function syncPolicyIntoLocalPreview() {
    if (!server.authenticated) return;
    const blockedSet = new Set(server.policy.blocked_domains || []);
    const c = child();
    if (typeof server.policy.weekend_limit_minutes === 'number') {
      c.weekend = server.policy.weekend_limit_minutes;
    }
    if (Array.isArray(server.policy.schedule) && server.policy.schedule.length === 7) {
      c.schedule = server.policy.schedule;
    }
    c.domains.forEach(d => {
      if (blockedSet.has(d.domain)) d.allowed = false;
    });
    blockedSet.forEach(dom => {
      if (!c.domains.some(d => d.domain === dom)) {
        c.domains.push({ domain: dom, group: 'Chưa phân loại', allowed: false });
      }
    });
  }

  function serverBlockedDomains() {
    if (server.authenticated) return [...(server.policy.blocked_domains || [])];
    return child().domains.filter(d => !d.allowed).map(d => d.domain);
  }

  /* =================================================================
   * 1. KHỞI TẠO VÀ LƯU TRẠNG THÁI (Dữ liệu mẫu cục bộ + đồng bộ)
   * ================================================================= */
  function prepareChild(c) {
    c.apps ||= structuredClone(window.BeDuyData.apps);
    c.domains ||= structuredClone(window.BeDuyData.domains);
    c.safeSearch ??= true; c.bonus ||= 0;
    try {
      const savedSch = JSON.parse(localStorage.getItem(SCHEDULE_STORAGE) || 'null');
      if (Array.isArray(savedSch) && savedSch.length === 7) c.schedule ||= savedSch;
    } catch { /* bỏ qua */ }
    c.schedule ||= Array.from({ length: 7 }, () => Array.from({ length: 48 }, (_, i) => i >= 12 && i < 42));
    c.devices.forEach(d => { d.locked ??= false; d.queue ||= []; });
    c.selectedDevice ||= c.devices[0]?.id;
  }

  function toast(message) {
    clearTimeout(toastTimer);
    const el = $('#toast');
    if (!el) return;
    el.className = 'toast';
    el.textContent = message;
    toastTimer = setTimeout(() => { el.className = ''; el.textContent = ''; }, 4200);
  }

  function celebrate() {
    if (motionPaused || matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    for (let i = 0; i < 18; i++) {
      const bit = document.createElement('i'); bit.className = 'confetti';
      bit.style.cssText = `--x:${40 + Math.random() * 20}%;--color:${['#2f54e0', '#ffc933', '#ff7a3d'][i % 3]};--dx:${(Math.random() - .5) * 450}px;--dy:${Math.random() * 300 - 150}px;--r:${Math.random() * 600}deg`;
      document.body.append(bit); setTimeout(() => bit.remove(), 1300);
    }
  }

  /* =================================================================
   * 2. GIAO DIỆN: MỖI HÀM TẠO NỘI DUNG CHO MỘT TRANG
   * ================================================================= */
  function nav() {
    const items = [
      ['dashboard', 'home'], ['profiles', 'users'], ['schedule', 'calendar'],
      ['apps', 'grid'], ['web', 'shield'], ['requests', 'message'],
      ['reports', 'chart'], ['audit', 'history'], ['privacy', 'lock'],
    ];
    const c = child();
    const accLabel = server.authenticated ? esc(server.email) : esc(state.profiles.parent);
    const accSub = server.authenticated ? 'Đã đăng nhập máy chủ' : 'Chưa đăng nhập máy chủ';
    return `<aside class="sidebar ${menuOpen ? 'open' : ''}" aria-label="Điều hướng phụ huynh">${logo()}<nav>${items.map(([id, i]) => `<a href="#${id}" class="nav-link ${route === id ? 'active' : ''}" ${route === id ? 'aria-current="page"' : ''}>${icon(i)}<span>${names[id]}</span>${id === 'requests' && pending().length ? `<b class="count" aria-label="${pending().length} lời nhắn đang chờ">${pending().length}</b>` : ''}</a>`).join('')}</nav><div class="sidebar-bottom"><div class="team-card"><div class="team-faces" aria-hidden="true"><span class="avatar">👩</span><i class="team-link"></i><span class="avatar">${c.emoji}</span></div><strong>Đội của ${esc(c.name)}</strong><span>Bố mẹ và con cùng đặt quy tắc, cùng xem kết quả.</span></div><a class="account" href="#account"><span><strong>${accLabel}</strong><br><span class="muted">${accSub}</span></span>${icon('chevron')}</a></div></aside>${menuOpen ? '<div class="sidebar-backdrop" data-action="menu"></div>' : ''}`;
  }

  function serverStatusPill() {
    if (!server.checked) return `<span class="badge">Đang kiểm tra máy chủ…</span>`;
    if (server.healthOk === false) return `<span class="badge red">Mất kết nối API</span>`;
    if (server.authenticated) return `<span class="badge green"><i class="dot live"></i>API thật · ${esc(server.email)}</span>`;
    return `<a href="#login" class="badge yellow" style="text-decoration:none">Chưa đăng nhập · Bấm để nối API</a>`;
  }

  function shell(content) {
    const errorBanner = server.bannerError
      ? `<div class="notice" role="alert" style="background:var(--peach-light);border-color:var(--red);margin-bottom:18px;display:flex;justify-content:space-between;align-items:center;gap:12px"><span><strong>Lỗi API:</strong> ${esc(server.bannerError)}</span><button type="button" class="btn text small" data-action="dismiss-error">Đóng</button></div>`
      : '';
    const authHint = (!server.authenticated && server.checked && route !== 'requirements' && route !== 'admin')
      ? `<div class="notice" style="margin-bottom:18px;display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap"><span>Bạn chưa đăng nhập tài khoản máy chủ nên số liệu bên dưới là <strong>dữ liệu mẫu cục bộ</strong>.</span><a href="#login" class="btn small">Đăng nhập / Đăng ký ngay ${icon('arrow')}</a></div>`
      : '';
    return `${nav()}<div class="app-body"><header class="topbar"><div class="row"><button class="icon-btn mobile-menu" data-action="menu" aria-label="Mở hoặc đóng menu">${icon('menu')}</button><div class="breadcrumb">${icon('home')}<span>Gia đình /</span><strong>${names[route] || ''}</strong></div></div><div class="top-actions">${serverStatusPill()}<button class="icon-btn" data-action="sync-now" title="Làm mới dữ liệu từ máy chủ" aria-label="Làm mới dữ liệu">${icon('history')}</button><button class="icon-btn" data-action="motion" aria-label="${motionPaused ? 'Bật' : 'Tạm dừng'} chuyển động" title="${motionPaused ? 'Bật' : 'Tạm dừng'} chuyển động">${icon(motionPaused ? 'sun' : 'pause')}</button><a href="#child" class="btn yellow small"><span class="long">Sang góc của con</span><span class="short">Góc của con</span> ${icon('arrow')}</a></div></header><main id="main" class="main">${errorBanner}${authHint}${content}${demoTools()}<footer class="page-footer"><span>BeDuyAI · Cùng con, từng phút vui</span><span>Nhóm Trình, Duy, Trí · FastAPI + SQLite</span></footer></main></div>`;
  }

  function intro(title, desc, extra = '') {
    return `<div class="page-intro"><div><p class="tag"><span class="tag-avatar">${child().emoji}</span>Đội của ${esc(child().name)}</p><h1>${title}</h1><p>${desc}</p></div>${extra || '<img class="intro-sun" src="assets/sun.svg" alt="">'}</div>`;
  }

  function deviceAppliedBadge(d) {
    if (!d) return '';
    const serverVer = server.policy.policy_version;
    if (d.applied_version === null || d.applied_version === undefined) {
      return badge('Chưa áp quy tắc', 'yellow');
    }
    if (d.applied_version >= serverVer) {
      return badge(`Đã áp quy tắc v${d.applied_version}`, 'green');
    }
    return badge(`Đã áp quy tắc v${d.applied_version} · chờ v${serverVer}`, 'yellow');
  }

  function childSelector() {
    const c = child();
    const realDevs = server.authenticated ? server.devices : [];
    const firstDev = realDevs[0];
    const activeDevName = server.authenticated
      ? (firstDev?.device_id || 'Chưa ghép thiết bị trên máy chủ')
      : (device()?.name || 'Chưa ghép thiết bị');
    const onlineCount = realDevs.filter(d => d.online).length;
    return `<div class="children-bar"><div class="child-chips">${state.children.map(ch => `<button class="child-chip ${ch.id === state.selected ? 'active' : ''}" data-action="select-child" data-id="${ch.id}"><span class="avatar">${ch.emoji}</span><span><strong>${esc(ch.name)}</strong> · ${ch.age} tuổi</span></button>`).join('')}<button class="btn text small" data-action="add-child">${icon('plus')} Thêm hồ sơ</button></div><div class="row"><span class="device-chip">${icon('monitor')}${esc(activeDevName)}</span>${server.authenticated ? (realDevs.length ? `<span class="badge ${onlineCount ? 'green' : 'yellow'}"><i class="dot ${onlineCount ? 'live' : ''}"></i>${onlineCount ? `${onlineCount}/${realDevs.length} Trực tuyến` : `${realDevs.length} Ngoại tuyến`}</span>${deviceAppliedBadge(firstDev)}` : badge('Chưa ghép thiết bị', '')) : badge(device()?.online ? 'Trực tuyến (mẫu)' : 'Ngoại tuyến (mẫu)', device()?.online ? 'green' : '')}</div></div>`;
  }

  function policyStatus() {
    if (server.authenticated) {
      const ver = server.policy.policy_version;
      const devs = server.devices;
      let syncNote = 'Chưa có thiết bị ghép đôi';
      if (devs.length === 1) {
        const av = devs[0].applied_version;
        syncNote = (av === null || av === undefined)
          ? `${esc(devs[0].device_id)} chưa áp quy tắc`
          : `${esc(devs[0].device_id)} đã áp quy tắc v${av}${av < ver ? ` (chờ đồng bộ v${ver})` : ''}`;
      } else if (devs.length > 1) {
        const synced = devs.filter(d => d.applied_version !== null && d.applied_version !== undefined && d.applied_version >= ver).length;
        syncNote = `${synced}/${devs.length} thiết bị đã áp quy tắc v${ver}`;
      }
      return `<div class="policy-status">${icon('check')}<span>Quy tắc máy chủ <strong>v${ver}</strong> · ${syncNote} · Ngày thường ${server.policy.daily_limit_minutes}p · Cuối tuần ${server.policy.weekend_limit_minutes ?? 120}p · Chặn ${(server.policy.blocked_domains || []).length} miền</span></div>`;
    }
    const d = device();
    return d ? `<div class="policy-status">${d.applied !== d.version ? '<span class="status-spin"></span>' : icon('check')}<span>Quy tắc mẫu v${d.version} · Chưa nối máy chủ</span></div>` : '<p class="note">Thêm thiết bị để xem trạng thái đồng bộ.</p>';
  }

  function chart(period = chartPeriod) {
    let values, labels, max;
    if (server.authenticated) {
      if (period === 'day') {
        const buckets = [0, 0, 0, 0, 0, 0, 0];
        const hrs = [8, 10, 12, 14, 16, 18, 20];
        server.events.filter(e => isToday(e.ts) && e.type !== 'override_granted' && e.duration_sec > 0).forEach(e => {
          const h = new Date(e.ts).getHours();
          let idx = hrs.findIndex(x => h <= x);
          if (idx < 0) idx = 6;
          buckets[idx] += Math.round(e.duration_sec / 60);
        });
        values = buckets;
        labels = ['≤8h', '10h', '12h', '14h', '16h', '18h', '20h+'];
      } else {
        const buckets = [0, 0, 0, 0, 0, 0, 0];
        server.events.filter(e => e.type !== 'override_granted' && e.duration_sec > 0).forEach(e => {
          const day = new Date(e.ts).getDay();
          const idx = day === 0 ? 6 : day - 1;
          buckets[idx] += Math.round(e.duration_sec / 60);
        });
        values = buckets;
        labels = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
      }
      max = Math.max(30, ...values);
    } else {
      const c = child(), weekly = c.erased ? [0, 0, 0, 0, 0, 0, 0] : [used(), 65, 52, 80, 60, 105, 90];
      values = period === 'day' ? (c.erased ? [0, 0, 0, 0, 0, 0, 0] : [5, 8, 2, 10, 8, 7, 5].map(n => Math.round(n * used() / 45))) : weekly;
      labels = period === 'day' ? ['8h', '9h', '10h', '13h', '14h', '15h', '16h'] : ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'];
      max = period === 'day' ? 20 : 120;
    }

    return `<div class="chart" aria-label="Biểu đồ ${period === 'day' ? 'theo giờ' : 'theo tuần'}: ${values.map((n, i) => `${labels[i]} ${n} phút`).join(', ')}"><div class="chart-grid">${[max, Math.round(max * .75), Math.round(max * .5), Math.round(max * .25), 0].map(n => `<span><i>${n}</i></span>`).join('')}</div><div class="bars">${values.map((n, i) => `<div class="bar-col" style="--h:${Math.min(n / max, 1) * 100}%"><div class="bar-stack" style="height:${Math.min(n / max, 1) * 100}%;--i:${i}"><span class="study" style="height:100%"></span></div><span class="bar-tooltip">${n} phút</span><label>${labels[i]}</label></div>`).join('')}</div></div><div class="legend"><span><i style="background:#8ba4ed"></i>Thời lượng sử dụng</span><span>${server.authenticated ? 'Dữ liệu thật từ GET /events (tối đa 20 sự kiện gần nhất)' : 'Dữ liệu minh họa'}</span></div>`;
  }

  function scheduleStrip(isChild = false) {
    return `<div class="schedule-strip ${isChild ? 'child-schedule' : ''}">${[['book', 'Giờ học', '16:00–17:00', 'learn'], ['sun', 'Giờ nghỉ', '18:00–19:00', 'rest'], ['game', 'Giờ chơi', '19:00–20:00', 'play']].map(([i, t, time, k]) => `<div class="schedule-item ${k}"><span class="zone-icon">${icon(i)}</span><div><strong>${t}</strong><small>${time}</small></div></div>`).join('')}</div>`;
  }

  function remote() {
    const devLabel = server.authenticated ? (server.devices[0]?.device_id || 'Chưa có thiết bị') : (device()?.name || 'Chưa có thiết bị');
    return `<div class="panel remote-bar"><h3>${icon('monitor')} Điều khiển ${esc(devLabel)}</h3><div class="row wrap"><button class="btn danger small" data-action="command" data-command="lock">${icon('lock')} Khóa ngay</button><button class="btn soft small" data-action="command" data-command="unlock">${icon('unlock')} Mở khóa</button><button class="btn soft small" data-action="command" data-command="bonus">${icon('plus')} 15 phút</button></div><span class="note">Lệnh khẩn &lt; 5 giây cần WebSocket + <code>/commands</code> (Trình làm ở Tuần 3)</span></div>`;
  }

  function requestCard() {
    const r = pending()[0];
    if (!r) return `<div class="panel request-card"><i class="tape"></i><span class="badge green">${icon('check')} Đã nghe hết</span><blockquote>Mọi lời nhắn đã được lắng nghe.</blockquote><p class="note">Con có thể gửi lời nhắn từ “Góc của con”.</p><div class="request-buttons"><a href="#child" class="btn soft">Ghé góc của con ${icon('arrow')}</a></div></div>`;
    const isReal = Boolean(r.ts);
    return `<div class="panel request-card"><i class="tape"></i><div class="between"><span class="badge ${isReal ? 'green' : 'peach'}">${icon('message')} ${isReal ? 'Yêu cầu thật từ /events' : 'Lời nhắn mẫu'}</span><span class="request-time">${isReal ? fmtTime(r.ts) : esc(r.time)}</span></div><blockquote>“${esc(isReal ? r.subject : r.reason)}”</blockquote><span class="note">${esc(isReal ? r.child_id : child().name)} · ${isReal ? esc(r.device_id) : `xin thêm ${r.minutes} phút`}</span><div class="request-buttons"><a href="#requests" class="btn">Xử lý yêu cầu ${icon('arrow')}</a></div></div>`;
  }

  function dashboard() {
    const c = child(), pct = Math.min(100, Math.round(used() / Math.max(quota(), 1) * 100)), waiting = pending().length;
    return `<section class="hero-dashboard"><div class="hero-copy"><p class="tag"><span class="tag-avatar">${c.emoji}</span>Đội của ${esc(c.name)}</p><h1>Hôm nay, cả nhà<br>cùng một đội.</h1><p>Cùng ${esc(c.name)} học, chơi và nghỉ đúng lúc. Mọi thay đổi giới hạn đều công khai với con.</p><div class="row wrap"><a href="#schedule" class="btn">${icon('clock')} Đặt hạn mức (API thật)</a><a href="#reports" class="btn secondary">${icon('chart')} Báo cáo từ event thật</a></div></div><div class="hero-art-wrap">${art()}<span class="art-sticker">Quy tắc minh bạch · v${server.authenticated ? server.policy.policy_version : 0}</span></div></section>${childSelector()}<section class="stats"><div class="stat blue"><div class="stat-top">${icon('clock')} Đã dùng hôm nay</div><div class="stat-value">${used()} <small>/ ${quota()} phút</small></div><div class="progress"><span style="width:${pct}%"></span></div><div class="stat-footer"><span>${server.authenticated ? 'Từ sự kiện thật GET /events' : 'Dữ liệu mẫu'}</span><b>${pct}%</b></div></div><div class="stat sun stat-with-sun"><div><div class="stat-top">${icon('sun')} Thời gian còn lại</div><div class="stat-value">${remaining()} <small>phút</small></div></div>${ring('mini')}<div class="progress"><span style="width:${100 - pct}%"></span></div><div class="stat-footer"><span>Giới hạn: ${quota()} phút</span><b>${100 - pct}%</b></div></div><a href="#requests" class="stat coral"><div class="stat-top">${icon('message')} Yêu cầu thêm giờ</div><div class="stat-value">${waiting} <small>yêu cầu</small></div><div class="stat-footer"><span>Nghe điều con cần</span>${icon('arrow')}</div></a></section><div class="dashboard-grid"><div class="stack"><section class="panel chart-card"><div class="between"><h2>Nhịp sinh hoạt</h2><div class="chart-tabs"><button class="${chartPeriod === 'day' ? 'active' : ''}" data-action="chart" data-value="day">Hôm nay</button><button class="${chartPeriod === 'week' ? 'active' : ''}" data-action="chart" data-value="week">Tuần này</button></div></div>${chart()}</section></div><div class="stack side">${requestCard()}<section class="panel"><div class="between"><h3>Hôm nay của cả đội</h3><a href="#schedule" class="btn text small">Sửa lịch ${icon('arrow')}</a></div>${scheduleStrip()}</section></div></div>${remote()}${policyStatus()}`;
  }

  function home() {
    const startHref = server.authenticated ? '#dashboard' : '#login';
    const startLabel = server.authenticated ? 'Vào Dashboard' : 'Đăng nhập / Đăng ký';
    return `<div class="landing"><nav class="landing-nav">${logo()}<div class="links"><a href="#home-team" data-scroll="home-team">Cả đội</a><a href="#home-features" data-scroll="home-features">Tính năng</a><a href="#home-steps" data-scroll="home-steps">Bắt đầu</a></div><a href="${startHref}" class="btn small">${startLabel} ${icon('arrow')}</a></nav><main id="main"><section class="landing-hero"><div><p class="tag"><span class="tag-avatar"><img src="assets/sun.svg" alt="" width="24" height="24"></span>BeDuyAI · Dashboard Web</p><h1>Bố mẹ và con,<br>một đội vui.</h1><p>Giúp cha mẹ cùng con đặt giờ dùng máy tính một cách minh bạch. Con biết quy tắc đang áp dụng, bố mẹ xem báo cáo từ sự kiện thật và nhật ký kiểm toán.</p><div class="row wrap"><a href="${startHref}" class="btn">${server.authenticated ? 'Mở góc bố mẹ' : 'Đăng nhập máy chủ'} ${icon('arrow')}</a><a href="#child" class="btn secondary">${icon('sun')} Góc của con</a></div><p class="note">${server.authenticated ? `Đang đăng nhập: ${esc(server.email)}` : 'Kết nối trực tiếp máy chủ FastAPI + SQLite'}</p></div><div class="hero-art-wrap"><img class="floating-sun" src="assets/sun.svg" alt="">${art()}<a href="#child" class="art-sticker">Hôm nay của ${esc(child().name)}<strong>Còn ${remaining()} phút</strong>Quy tắc v${server.authenticated ? server.policy.policy_version : 0} minh bạch.</a></div></section><div class="benefit-strip">${[['clock', 'Giờ giấc cân bằng', ''], ['heart', 'Quy tắc cùng hiểu', 'peach'], ['users', 'Cả nhà một đội', 'yellow']].map(([i, t, c]) => `<div><span class="tile-icon ${c}">${icon(i)}</span><strong>${t}</strong></div>`).join('')}</div><section id="home-team" class="landing-section"><h2 class="landing-title">Hai người chơi, một sân chơi.</h2><p class="landing-description">Bố mẹ và con xem cùng một dữ liệu từ máy chủ. Mỗi người có một góc riêng để làm phần của mình.</p><div class="partner"><a href="#dashboard" class="panel"><div class="between"><h3>Góc của bố mẹ</h3>${icon('arrow')}</div>${chart()}<p class="note">Đặt quota thật (PUT /policy), xem sự kiện &amp; nhật ký kiểm toán.</p></a><a href="#child" class="panel" style="background:var(--sun-light)"><div class="between"><h3>Góc của con</h3>${icon('arrow')}</div>${ring()}<p class="note" style="text-align:center">Xem giờ còn lại, ai đã đổi quy tắc, xin thêm giờ.</p></a></div></section><section id="home-features" class="landing-section"><h2 class="landing-title">Ba việc nhỏ, cả đội cùng làm.</h2><p class="landing-description">Mỗi việc có phần của bố mẹ và phần của con.</p><div class="three-col">${[['clock', 'Đặt quota & lịch minh bạch', 'Đặt giới hạn phút mỗi ngày qua API thật, tự tăng phiên bản chính sách để máy con đồng bộ.'], ['globe', 'Chặn tên miền rõ ràng', 'Thêm hoặc bỏ chặn tên miền qua PUT /policy, kèm lý do để con hiểu.'], ['heart', 'Báo cáo & nhật ký thật', 'Tổng hợp từ 7 trường / 9 loại sự kiện SQLite và nhật ký kiểm toán công khai.']].map(([i, t, p]) => `<article class="feature"><div class="feature-visual">${icon(i)}</div><h3>${t}</h3><p>${p}</p></article>`).join('')}</div></section><section id="home-steps" class="steps gingham"><h2 class="landing-title">Ba bước để cả đội vào sân</h2><div class="steps-grid">${[['Đăng ký tài khoản', 'Tạo tài khoản phụ huynh với mật khẩu băm Argon2id trên máy chủ.'], ['Gán thiết bị của con', 'Gán mã thiết bị (vd: may-cua-an) qua POST /devices.'], ['Đặt quota & xem báo cáo', 'Lưu giới hạn giờ qua PUT /policy và theo dõi sự kiện từ GET /events.']].map(([t, p], i) => `<div class="step"><span class="step-number">${i + 1}</span><h3>${t}</h3><p>${p}</p></div>`).join('')}</div></section><section class="landing-cta"><div><h2>Một chút cân bằng,<br>thêm nhiều niềm vui.</h2></div><img src="assets/sun.svg" alt=""><a href="${startHref}" class="btn yellow">${startLabel} ${icon('arrow')}</a></section></main><footer class="landing-footer">${logo()}<a href="#privacy">Quyền riêng tư</a><span>Nhóm Trình · Duy · Trí</span><button class="btn text small" data-action="motion">${motionPaused ? 'Bật' : 'Tạm dừng'} chuyển động</button></footer></div>`;
  }

  function profiles() {
    const c = child();
    const realList = server.devices;
    return intro('Hồ sơ & thiết bị của con.', 'Kết nối máy của con bằng mã ghép 8 ký tự (POST /pairing-codes) và theo dõi trạng thái online, phiên bản quy tắc đã áp.', `<button class="btn" data-action="pair">${icon('plus')} Kết nối máy</button>`) + childSelector() + `<div class="two-col"><section class="panel"><div class="profile-head"><span class="avatar">${c.emoji}</span><div><h2>${esc(c.name)}</h2><p class="muted">${c.age} tuổi · Hồ sơ minh họa</p></div></div><form id="profile-form"><div class="form-grid"><div class="field"><label for="child-name">Tên của con</label><input id="child-name" name="name" value="${esc(c.name)}" maxlength="30" required></div><div class="field"><label for="child-age">Độ tuổi</label><input id="child-age" name="age" type="number" min="1" max="17" value="${c.age}" required></div></div><p class="note section-space">Hiện tại máy chủ áp dụng chung một chính sách theo tài khoản phụ huynh.</p><div class="section-space"><button class="btn" type="submit">Lưu hồ sơ cục bộ</button></div></form><div class="divider"></div><div class="privacy-row">${icon('heart')}<div><strong>Cùng con hiểu quy tắc</strong><p class="note">Giải thích và ghi nhận việc con đã được thông báo.</p><button class="btn text small" data-action="informed">${c.informed ? 'Đã ghi nhận việc giải thích' : 'Ghi nhận đã giải thích cho con'}</button></div></div></section><section class="panel"><div class="between wrap"><h2>Thiết bị trên máy chủ</h2><button class="btn small" data-action="pair">${icon('plus')} Kết nối máy</button></div><p class="note section-space">Bấm <strong>Kết nối máy</strong> để lấy mã 8 ký tự thật từ máy chủ nhập vào Agent của con (hạn 10 phút, dùng 1 lần).</p>${server.authenticated ? (realList.length ? realList.map(d => `<article class="device-card"><div class="between wrap"><div class="row"><span class="tile-icon">${icon('monitor')}</span><div><h3>${esc(d.device_id)}</h3><p class="note">${d.last_seen ? 'Nhịp tim cuối: ' + fmtTime(new Date(d.last_seen * 1000).toISOString()) : 'Chưa nhận nhịp tim từ Agent'}</p></div></div><span class="badge ${d.online ? 'green' : 'yellow'}"><i class="dot ${d.online ? 'live' : ''}"></i>${d.online ? 'Trực tuyến' : 'Ngoại tuyến'}</span></div><div class="device-status">${deviceAppliedBadge(d)}${badge('Máy chủ v' + server.policy.policy_version)}</div><div class="between section-space"><span class="note">Agent tự gửi nhịp tim mỗi 60 giây</span><button class="btn danger small" type="button" data-action="revoke-real-device" data-id="${esc(d.device_id)}">Thu hồi</button></div></article>`).join('') : '<p class="empty">Chưa có thiết bị nào. Bấm <strong>Kết nối máy</strong> để lấy mã ghép đôi 8 ký tự.</p>') : '<p class="empty">Hãy đăng nhập để kết nối và xem thiết bị thật từ máy chủ.</p>'}<details class="section-space"><summary class="note" style="cursor:pointer">Gán thủ công bằng device_id (chỉ dùng khi thử nhanh)</summary><form id="bind-device-form" class="row section-space" novalidate><input id="bind-device-id" name="device_id" placeholder="Mã thiết bị, vd: may-cua-an" required><button class="btn secondary small" type="submit">Gán thủ công</button></form><div class="error" id="bind-device-error" role="alert"></div></details></section></div><section class="panel section-space"><div class="between wrap"><h2>Tài khoản đăng nhập của con (<code>/child-accounts</code>)</h2>${badge(server.authenticated ? server.childAccounts.length + ' tài khoản' : 'Chưa đăng nhập', server.authenticated ? 'green' : 'yellow')}</div><p class="note section-space">Tạo tài khoản riêng để con tự đăng nhập vào góc minh bạch (chỉ xem được báo cáo và nhật ký thay đổi, mọi đường của bố mẹ sẽ bị <code>403</code>).</p>${server.authenticated ? `<form id="create-child-account-form" class="section-space" novalidate><div class="form-grid"><div class="field"><label for="child-acc-email">Email của con</label><input id="child-acc-email" name="email" type="email" placeholder="con@test.com" required></div><div class="field"><label for="child-acc-pw">Mật khẩu (≥ 10 ký tự)</label><input id="child-acc-pw" name="password" type="password" placeholder="Tối thiểu 10 ký tự" required></div></div><div class="error" id="child-acc-error" role="alert"></div><button class="btn section-space" type="submit">${icon('plus')} Tạo tài khoản cho con</button></form><div class="divider"></div>${server.childAccounts.length ? server.childAccounts.map(ca => `<div class="list-row"><div><strong>${esc(ca.email)}</strong><p class="note">ID #${ca.id} · Quyền <code>child</code></p></div><button class="btn danger small" type="button" data-action="delete-child-account" data-id="${ca.id}">Xóa</button></div>`).join('') : '<p class="empty">Chưa có tài khoản con nào.</p>'}` : '<p class="empty">Hãy đăng nhập tài khoản phụ huynh để tạo tài khoản cho con.</p>'}</section>`;
  }

  function schedulePage() {
    const c = child();
    const currentQuota = server.authenticated ? server.policy.daily_limit_minutes : c.quota;
    const currentWeekend = server.authenticated ? (server.policy.weekend_limit_minutes ?? c.weekend) : c.weekend;
    return intro('Có giờ học. Có giờ chơi.', 'Đặt giới hạn phút mỗi ngày và lịch tuần lưu trực tiếp qua GET/PUT /policy.') + childSelector() + `<div class="two-col"><section class="panel"><div class="between"><h2>Thời gian mỗi ngày (API thật)</h2>${badge(server.authenticated ? 'v' + server.policy.policy_version : 'Chưa nối API', server.authenticated ? 'green' : 'yellow')}</div><form id="quota-form" class="section-space" novalidate><div class="form-grid"><div class="field"><label for="weekday">Ngày thường · phút/ngày (0 – 1440)</label><input id="weekday" name="weekday" type="number" value="${currentQuota}"></div><div class="field"><label for="weekend">Cuối tuần · phút/ngày (0 – 1440)</label><input id="weekend" name="weekend" type="number" value="${currentWeekend}"></div></div><div class="error" id="quota-error" role="alert"></div><div class="row wrap section-space"><button class="btn" type="submit">Lưu thời gian lên máy chủ ${icon('check')}</button><button class="btn secondary small" type="button" data-action="test-quota-422">Thử lỗi 422 (5000p)</button></div></form>${policyStatus()}</section><section class="panel" style="background:var(--yellow-light)"><p class="eyebrow">Nhắc nhẹ để con kịp lưu bài</p><h2>10 phút. 5 phút. 1 phút.</h2><p class="note section-space">Khi phụ huynh lưu chính sách mới, <code>policy_version</code> trên máy chủ tự tăng lên 1. Agent trên máy con hỏi <code>GET /policy</code> mỗi 30–60 giây để áp dụng bản mới minh bạch.</p><div class="requirement-list"><div class="requirement">${icon('check')}Kiểm tra lỗi HTTP 422 nếu nhập phút ngoài 0–1440.</div><div class="requirement">${icon('check')}Ghi nhận thao tác vào Nhật ký kiểm toán (<code>GET /audit</code>).</div></div></section></div><section class="panel section-space"><div class="between wrap"><div><h2>Lịch tuần của ${esc(c.name)} (<code>PUT /policy</code>)</h2><p class="note">Mỗi ô 30 phút · Bấm <strong>Lưu lịch tuần</strong> để lưu vào SQLite và tăng <code>policy_version</code>.</p></div><div class="row"><button class="btn secondary small" data-action="schedule-preset" data-value="school">06:00–21:00 mỗi ngày</button><button class="btn secondary small" data-action="schedule-preset" data-value="clear">Xóa lịch</button></div></div><div class="schedule-scroll"><div class="schedule-hours"><span>00:00</span><span>06:00</span><span>12:00</span><span>18:00</span><span>24:00</span></div><div class="schedule-grid" id="schedule-grid">${c.schedule.map((day, di) => `<span class="day-label">${['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN'][di]}</span>${day.map((on, si) => `<button class="slot ${on ? 'on' : ''}" aria-pressed="${on}" aria-label="${['Thứ hai', 'Thứ ba', 'Thứ tư', 'Thứ năm', 'Thứ sáu', 'Thứ bảy', 'Chủ nhật'][di]} ${String(Math.floor(si / 2)).padStart(2, '0')}:${si % 2 ? '30' : '00'}" data-day="${di}" data-slot="${si}"></button>`).join('')}`).join('')}</div></div><div class="between wrap section-space"><p class="note" id="schedule-hint">Lịch có đủ 7 × 48 ô. Thay đổi sẽ lưu lên máy chủ khi bấm Lưu lịch tuần.</p><button class="btn" data-action="save-schedule">Lưu lịch tuần ${icon('check')}</button></div></section>`;
  }

  function appsPage() {
    const c = child();
    return intro('Những ứng dụng con được khám phá.', 'Danh sách mẫu trên giao diện (chờ mở rộng schema policy + hash SHA-256 ở Tuần 3).') + childSelector() + `<section class="panel"><div class="toolbar"><h2>Ứng dụng trên máy ${badge('Dữ liệu mẫu · chờ Tuần 3', 'yellow')}</h2><input id="app-search" type="search" placeholder="Tìm tên ứng dụng…" aria-label="Tìm ứng dụng" value="${esc(appFilter)}"></div><div id="app-list">${appRows()}</div><p class="note section-space">Hiện backend Tuần 2 chỉ lưu <code>daily_limit_minutes</code> và <code>blocked_domains</code>. Chặn ứng dụng theo tên tiến trình + SHA-256 sẽ nối ở Tuần 3.</p></section>`;
  }

  function appRows() {
    const rows = child().apps.map((a, i) => ({ a, i })).filter(({ a }) => (a.name + ' ' + a.process).toLowerCase().includes(appFilter.toLowerCase()));
    return rows.length ? rows.map(({ a, i }) => `<div class="list-row"><span class="tile-icon ${i % 2 ? 'peach' : ''}">${icon(a.group === 'Học tập' ? 'book' : a.group === 'Trò chơi' ? 'game' : 'grid')}</span><div class="row-content"><h3>${esc(a.name)}</h3><p class="sub">${esc(a.process)} · ${esc(a.group)}</p><code>SHA-256: ${a.hash.repeat(8)}</code></div><button class="btn text small" data-action="app-detail" data-index="${i}">${a.allowed ? 'Cho phép' : 'Đang chặn'}</button>${toggle(a.allowed, 'toggle-app', i, 'Cho phép ' + a.name)}</div>`).join('') : '<p class="empty">Không tìm thấy ứng dụng.</p>';
  }

  function webPage() {
    const c = child();
    return intro('Một thế giới số vừa tầm con.', 'Danh sách tên miền bị chặn nối trực tiếp với PUT /policy trên máy chủ.') + childSelector() + `<section class="panel"><div class="toolbar"><h2>Tên miền bị chặn (<code>blocked_domains</code> · API thật)</h2><div class="row"><input id="domain-search" type="search" placeholder="Tìm tên miền…" aria-label="Tìm tên miền" value="${esc(domainFilter)}"><button class="btn soft small" data-action="add-domain">${icon('plus')} Thêm miền chặn</button></div></div><div class="error" id="web-error" role="alert"></div><div id="domain-list">${domainRows()}</div>${policyStatus()}<p class="note section-space">Mỗi khi thêm/bỏ chặn tên miền, dashboard gọi <code>PUT /policy</code> để lưu vào SQLite và tăng <code>policy_version</code>.</p></section><section class="panel section-space"><div class="between"><h2>6 nhóm nội dung &amp; SafeSearch (chờ Tuần 3)</h2>${badge('Dữ liệu mẫu', 'yellow')}</div><div class="category-grid section-space">${state.groups.map((g, i) => { const allowed = c.groupRules?.[g] ?? i < 2; return `<div class="category-pill"><div class="between"><strong>${g}</strong>${toggle(allowed, 'toggle-group', i, 'Cho phép nhóm ' + g)}</div><p class="note">${allowed ? 'Cho phép' : 'Chặn'} (mẫu cục bộ)</p></div>`; }).join('')}</div><div class="list-row section-space"><div><h3>SafeSearch</h3><p class="sub">Chờ agent DNS proxy hỗ trợ ở Tuần 3.</p></div>${toggle(c.safeSearch, 'safe-search', 0, 'Bật SafeSearch')}</div></section>`;
  }

  function domainRows() {
    if (server.authenticated) {
      const blocked = (server.policy.blocked_domains || []).filter(d => d.toLowerCase().includes(domainFilter.toLowerCase()));
      return blocked.length
        ? `<div class="table-wrap"><table><thead><tr><th>Tên miền đang bị chặn trên máy chủ</th><th>Trạng thái</th><th></th></tr></thead><tbody>${blocked.map(d => `<tr><td><strong>${esc(d)}</strong></td><td>${badge('Đang chặn', 'red')}</td><td><button class="btn text small" data-action="remove-server-domain" data-domain="${esc(d)}">Bỏ chặn</button></td></tr>`).join('')}</tbody></table></div>`
        : '<p class="empty">Chưa có tên miền nào bị chặn trên máy chủ (<code>blocked_domains: []</code>). Bấm “Thêm miền chặn” để thử lưu.</p>';
    }
    const rows = child().domains.map((d, i) => ({ d, i })).filter(({ d }) => (d.domain + ' ' + d.group).toLowerCase().includes(domainFilter.toLowerCase()));
    return rows.length ? `<div class="table-wrap"><table><thead><tr><th>Tên miền &amp; miền con</th><th>Nhóm</th><th>Quy tắc</th><th></th></tr></thead><tbody>${rows.map(({ d, i }) => `<tr><td><strong>${esc(d.domain)}</strong></td><td>${esc(d.group)}</td><td>${toggle(d.allowed, 'toggle-domain', i, 'Cho phép ' + d.domain)}</td><td><button class="btn text small" data-action="edit-domain" data-index="${i}">Sửa</button></td></tr>`).join('')}</tbody></table></div>` : '<p class="empty">Không tìm thấy tên miền.</p>';
  }

  function requestsPage() {
    const realReqs = server.authenticated ? serverRequests() : [];
    const list = server.authenticated
      ? realReqs
      : state.requests.filter(r => r.child === child().id && (requestFilter === 'all' || r.status === requestFilter));

    return intro('Mỗi lời nhắn đều đáng lắng nghe.', 'Hiển thị yêu cầu xin thêm giờ (unlock_request) từ GET /events.') + childSelector() + `<section class="panel"><div class="between wrap section-space"><h2>Danh sách yêu cầu</h2><div class="row">${badge(server.authenticated ? (realReqs.length ? `${realReqs.length} event thật từ GET /events` : 'Chưa có unlock_request thật') : 'Dữ liệu mẫu', server.authenticated && realReqs.length ? 'green' : 'yellow')}${server.authenticated ? `<button class="btn soft small" type="button" data-action="send-sample-request">Thử gửi 1 yêu cầu xin thêm giờ</button>` : ''}</div></div>${server.authenticated ? (realReqs.length ? realReqs.map(r => `<article class="list-row"><span class="tile-icon yellow">${icon('message')}</span><div class="row-content"><h3>${esc(r.child_id)} (${esc(r.device_id)}) xin thêm giờ</h3><p style="margin-top:6px;font-size:13px">“${esc(r.subject)}”</p><p class="sub">Gửi lúc ${fmtTime(r.ts)} · Policy v${esc(r.policy_id)}</p></div><div class="row">${r.handled ? badge('Đã cho +15 phút', 'green') : `<button class="btn small" data-action="approve-real-req" data-device="${esc(r.device_id)}" data-child="${esc(r.child_id)}">Cho +15 phút (POST /events)</button>`}</div></article>`).join('') : `<div class="empty">${icon('message')}<p>Chưa có sự kiện <code>unlock_request</code> nào trong 20 sự kiện gần nhất.</p><p class="note">Bấm nút <strong>Thử gửi 1 yêu cầu xin thêm giờ</strong> ở trên hoặc sang <a href="#child">Góc của con</a> rồi bấm <strong>Xin thêm giờ</strong>.</p></div>`) : (list.length ? list.map(r => `<article class="list-row"><span class="tile-icon yellow">${icon('message')}</span><div class="row-content"><h3>${esc(child().name)} muốn thêm ${r.minutes} phút</h3><p style="margin-top:7px;font-size:12px">“${esc(r.reason)}”</p><p class="sub">Gửi lúc ${esc(r.time)}</p></div>${r.status === 'pending' ? `<div class="stack" style="gap:7px"><button class="btn small" data-action="approve" data-id="${r.id}">Duyệt +${r.minutes} phút</button><button class="btn secondary small" data-action="reject" data-id="${r.id}">Để lúc khác</button></div>` : badge(r.status === 'approved' ? 'Đã duyệt' : 'Đã phản hồi', r.status === 'approved' ? 'green' : 'peach')}</article>`).join('') : `<div class="empty">${icon('message')}<p>Chưa có lời nhắn ở đây.</p></div>`)}<p class="note section-space">Lưu ý Tuần 3: Đẩy lệnh tức thời dưới 5 giây xuống Windows Service cần <code>/commands</code> + WebSocket.</p></section>`;
  }

  function reportsPage(isChild = false) {
    const c = child();
    if (isChild && server.authenticated && server.role === 'child' && server.childToday) {
      const ct = server.childToday;
      const maxApp = ct.apps[0]?.minutes || ct.apps[0]?.count || 1;
      const usedText = ct.used_minutes !== null && ct.used_minutes !== undefined
        ? `${ct.used_minutes} <small>phút</small>`
        : `<span style="font-size:1rem">Chờ máy gửi số</span>`;
      return `<div class="page-intro"><div><p class="eyebrow">Góc minh bạch của em</p><h1>Hôm nay em đã dùng gì?</h1><p>Mọi số liệu dưới đây được lấy từ máy chủ để em và bố mẹ cùng xem rõ ràng.</p></div></div><section class="child-hero"><div><div class="stats" style="margin:0"><div class="stat"><div class="stat-top">Giới hạn hôm nay</div><div class="stat-value">${ct.limit_minutes} <small>phút</small></div></div><div class="stat"><div class="stat-top">Đã dùng hôm nay</div><div class="stat-value">${usedText}</div></div><div class="stat peach"><div class="stat-top">Lần bị tạm chặn</div><div class="stat-value">${ct.blocked_count} <small>lần</small></div></div><div class="stat yellow"><div class="stat-top">Lời nhắn xin thêm giờ</div><div class="stat-value">${ct.requests.length} <small>lần</small></div></div></div></div><div class="hero-art-wrap">${art()}<span class="art-sticker">Cân bằng giờ học và giờ chơi nhé!</span></div></section><div class="two-col section-space"><section class="panel"><h2>Top 5 ứng dụng em đã mở</h2><div class="report-bars">${ct.apps.length ? ct.apps.map(a => reportBar(a.name, a.minutes || a.count, maxApp, a.minutes ? 'phút' : 'lượt')).join('') : '<p class="empty">Hôm nay chưa có ứng dụng nào được ghi nhận.</p>'}</div></section><section class="panel"><h2>Những trang / ứng dụng vừa bị chặn</h2>${ct.blocked.length ? ct.blocked.map(b => `<div class="list-row"><div><strong>${esc(b.subject)}</strong><p class="note">${esc(EVENT_LABELS[b.type] || b.type)} · ${fmtTime(b.ts)}</p></div>${badge('Đã chặn', 'red')}</div>`).join('') : '<p class="empty">Hôm nay chưa có trang hay ứng dụng nào bị chặn.</p>'}</section></div><section class="panel section-space"><h2>Lời nhắn xin thêm giờ</h2>${ct.requests.length ? ct.requests.map(r => `<div class="list-row"><div><strong>${esc(r.subject)}</strong><p class="note">${fmtTime(r.ts)}</p></div>${badge(r.type === 'override_granted' ? 'Bố mẹ đã cho thêm giờ' : 'Đang chờ bố mẹ xem', r.type === 'override_granted' ? 'green' : 'yellow')}</div>`).join('') : '<p class="empty">Chưa có yêu cầu thêm giờ nào.</p>'}</section>`;
    }
    if (server.authenticated) {
      const evs = server.events;
      const scoped = reportPeriod === 'day' ? evs.filter(e => isToday(e.ts)) : evs;
      const totalMin = Math.round(scoped.filter(e => e.type !== 'override_granted').reduce((s, e) => s + (e.duration_sec || 0), 0) / 60);
      const blockedCount = scoped.filter(e => ['blocked_app', 'blocked_domain'].includes(e.type)).length;
      const reqCount = scoped.filter(e => e.type === 'unlock_request').length;

      const appAgg = {}, domAgg = {};
      scoped.forEach(e => {
        if (['app_start', 'app_stop', 'blocked_app'].includes(e.type)) {
          appAgg[e.subject] = (appAgg[e.subject] || 0) + Math.max(1, Math.round((e.duration_sec || 0) / 60));
        }
        if (['domain_query', 'blocked_domain'].includes(e.type)) {
          domAgg[e.subject] = (domAgg[e.subject] || 0) + 1;
        }
      });
      const topApps = Object.entries(appAgg).sort((a, b) => b[1] - a[1]).slice(0, 10);
      const topDoms = Object.entries(domAgg).sort((a, b) => b[1] - a[1]).slice(0, 10);
      const maxApp = topApps[0]?.[1] || 1;
      const maxDom = topDoms[0]?.[1] || 1;

      const filteredRows = evs.filter(e => (!eventTypeFilter || e.type === eventTypeFilter) && (!eventDeviceFilter || e.device_id === eventDeviceFilter));

      return `${isChild ? `<div class="page-intro"><div><p class="eyebrow">Báo cáo của em</p><h1>Hôm nay em đã dùng gì?</h1><p>Em và bố mẹ xem cùng một dữ liệu thật từ máy chủ.</p></div></div>` : intro('Báo cáo từ sự kiện thật.', 'Tổng hợp trực tiếp từ GET /events trên SQLite.') + childSelector()}<div class="toolbar"><div class="tabs" style="margin:0">${[['day', 'Hôm nay'], ['week', 'Tất cả (20 mới nhất)']].map(([id, t]) => `<button class="tab ${reportPeriod === id ? 'active' : ''}" data-action="report-period" data-value="${id}">${t}</button>`).join('')}</div><div class="row"><button class="btn secondary small" data-action="export-csv">${icon('download')} Xuất CSV thật</button><button class="btn secondary small" data-action="export-events">Xuất JSON thật</button></div></div><div class="stats"><div class="stat"><div class="stat-top">Tổng thời lượng (từ event)</div><div class="stat-value">${totalMin} <small>phút</small></div></div><div class="stat peach"><div class="stat-top">Số lần bị chặn</div><div class="stat-value">${blockedCount} <small>lần</small></div></div><div class="stat yellow"><div class="stat-top">Yêu cầu thêm giờ</div><div class="stat-value">${reqCount} <small>lần</small></div></div></div><section class="panel chart-card"><div class="between"><h2>Biểu đồ thời lượng từ sự kiện thật</h2><span class="badge green">GET /events (${evs.length} sự kiện)</span></div>${chart(reportPeriod)}</section><div class="two-col section-space"><section class="panel"><h2>Top ứng dụng (từ event thật)</h2><div class="report-bars">${topApps.length ? topApps.map(([name, n]) => reportBar(name, n, maxApp, 'phút')).join('') : '<p class="empty">Chưa có sự kiện ứng dụng nào.</p>'}</div></section><section class="panel"><h2>Top tên miền (từ event thật)</h2><div class="report-bars">${topDoms.length ? topDoms.map(([name, n]) => reportBar(name, n, maxDom, 'lượt')).join('') : '<p class="empty">Chưa có sự kiện tên miền nào.</p>'}</div></section></div>${!isChild ? `<section class="panel section-space"><div class="toolbar"><h2>Chi tiết sự kiện trên máy chủ</h2><div class="row"><select id="event-device-filter" aria-label="Lọc theo thiết bị" style="width:auto"><option value="">Tất cả thiết bị</option>${server.devices.map(d => `<option value="${esc(d.device_id)}" ${eventDeviceFilter === d.device_id ? 'selected' : ''}>${esc(d.device_id)}</option>`).join('')}</select><select id="event-type-filter" aria-label="Lọc theo loại sự kiện" style="width:auto"><option value="">Tất cả loại</option>${Object.entries(EVENT_LABELS).map(([k, v]) => `<option value="${k}" ${eventTypeFilter === k ? 'selected' : ''}>${v}</option>`).join('')}</select></div></div><div class="table-wrap"><table><thead><tr><th>Thời gian</th><th>Thiết bị</th><th>Bé</th><th>Loại</th><th>Đối tượng</th><th>Thời lượng</th><th>Policy</th></tr></thead><tbody>${filteredRows.length ? filteredRows.map(e => `<tr><td>${fmtTime(e.ts)}</td><td>${esc(e.device_id)}</td><td>${esc(e.child_id)}</td><td>${badge(EVENT_LABELS[e.type] || e.type, e.type.startsWith('blocked') || e.type === 'locked' ? 'red' : e.type === 'unlock_request' ? 'yellow' : 'green')}</td><td><strong>${esc(e.subject)}</strong></td><td>${e.duration_sec ? Math.round(e.duration_sec) + 's' : '–'}</td><td>v${esc(e.policy_id)}</td></tr>`).join('') : '<tr><td colspan="7" class="empty">Chưa có sự kiện thật nào. Hãy dùng khung bên dưới để gửi thử sự kiện.</td></tr>'}</tbody></table></div></section><section class="panel section-space"><div class="between wrap"><div><h2>Gửi sự kiện thật (<code>POST /events</code>)</h2><p class="note">Giả lập máy của con gửi sự kiện đúng 7 trường để kiểm tra báo cáo T2-22.</p></div><button class="btn soft small" type="button" data-action="seed-events">Gửi nhanh 5 sự kiện mẫu</button></div><form id="send-event-form" class="section-space" novalidate><div class="form-grid"><div class="field"><label for="ev-device">Thiết bị đã gán</label><select id="ev-device" name="device_id">${server.devices.length ? server.devices.map(d => `<option value="${esc(d.device_id)}">${esc(d.device_id)}</option>`).join('') : '<option value="thiet-bi-chua-gan">thiet-bi-chua-gan (sẽ bị 403)</option>'}</select></div><div class="field"><label for="ev-child">Mã bé (child_id)</label><input id="ev-child" name="child_id" value="an" required></div><div class="field"><label for="ev-type">Loại sự kiện (9 loại)</label><select id="ev-type" name="type">${Object.entries(EVENT_LABELS).map(([k, v]) => `<option value="${k}">${v} (${k})</option>`).join('')}</select></div><div class="field"><label for="ev-subject">Đối tượng (subject)</label><input id="ev-subject" name="subject" value="chrome.exe" required></div><div class="field"><label for="ev-dur">Thời lượng (duration_sec)</label><input id="ev-dur" name="duration_sec" type="number" value="600"></div></div><div class="error" id="send-event-error" role="alert"></div><button class="btn section-space" type="submit">Gửi sự kiện lên máy chủ</button></form></section>` : ''}`;
    }

    const vals = c.erased ? [] : [['Paint', 20], ['Word', 12], ['Trình duyệt', 8], ['Game xếp hình', 5]];
    const multiplier = reportPeriod === 'week' ? 7 : 1;
    return `${isChild ? `<div class="page-intro"><div><p class="eyebrow">Báo cáo của em</p><h1>Hôm nay em đã dùng gì?</h1><p>Đang ở chế độ dữ liệu mẫu cục bộ.</p></div></div>` : intro('Cùng nhìn lại một ngày của con.', 'Chưa đăng nhập máy chủ — đang hiển thị dữ liệu mẫu.') + childSelector()}<div class="toolbar"><div class="tabs" style="margin:0">${[['day', 'Hôm nay'], ['week', 'Tuần này']].map(([id, t]) => `<button class="tab ${reportPeriod === id ? 'active' : ''}" data-action="report-period" data-value="${id}">${t}</button>`).join('')}</div><div class="row"><button class="btn secondary small" data-action="export-csv">${icon('download')} Xuất CSV mẫu</button><button class="btn secondary small" data-action="export-events">JSON mẫu</button></div></div><div class="stats"><div class="stat"><div class="stat-top">Thời gian mẫu</div><div class="stat-value">${reportPeriod === 'week' ? (c.erased ? 0 : used() + 452) : used()} <small>phút</small></div></div><div class="stat peach"><div class="stat-top">Số lần bị chặn</div><div class="stat-value">${(state.blocked[c.id] || 0) * (reportPeriod === 'week' ? 3 : 1)} <small>lần</small></div></div><div class="stat yellow"><div class="stat-top">Yêu cầu</div><div class="stat-value">${state.requests.filter(r => r.child === c.id).length} <small>lời nhắn</small></div></div></div><div class="two-col section-space"><section class="panel"><h2>Top ứng dụng (mẫu)</h2><div class="report-bars">${vals.length ? vals.map(([name, n]) => reportBar(name, Math.round(n * used() / 45) * multiplier, Math.max(used() * multiplier, 1))).join('') : '<p class="empty">Chưa có dữ liệu.</p>'}</div></section><section class="panel"><h2>Top tên miền (mẫu)</h2><div class="report-bars">${c.erased ? '<p class="empty">Chưa có dữ liệu.</p>' : ['example.edu', 'stories.example.org', 'games.example.net'].map((d, i) => reportBar(d, (5 - i) * multiplier, 5 * multiplier, 'lượt')).join('')}</div></section></div>`;
  }

  function reportBar(name, n, max, unit = 'phút') {
    return `<div class="report-row"><span>${esc(name)}</span><div class="progress"><span style="width:${Math.min(100, n / Math.max(max, 1) * 100)}%"></span></div><span class="muted">${n} ${unit}</span></div>`;
  }

  function auditPage(isChild = false) {
    if (server.authenticated) {
      const logs = (isChild && server.role === 'child') ? server.childAudit : server.audit;
      return (isChild ? intro('Ai đã đổi quy tắc của em?', 'Em xem được những thay đổi bố mẹ đã chỉnh (không hiện lịch sử đăng nhập của bố mẹ).') : intro('Nhật ký thay đổi thật (<code>GET /audit</code>).', 'Ghi lại mọi lần đăng nhập, gán thiết bị và sửa chính sách.')) + (!isChild ? childSelector() : '') + `<section class="panel notebook">${logs.length ? logs.map(a => `<article class="list-row"><span class="tile-icon">${icon('pencil')}</span><div class="row-content"><div class="between wrap"><h3>${esc(AUDIT_LABELS[a.action] || a.action)}</h3><span class="note">${fmtTime(a.ts)}</span></div><p class="sub">${esc(server.email)} · SQLite <code>audit_log</code></p>${a.detail ? `<div class="audit-value"><strong>${esc(a.detail)}</strong></div>` : ''}</div></article>`).join('') : '<p class="empty">Chưa có dòng nhật ký nào trên máy chủ.</p>'}</section>`;
    }
    const logs = state.audit.filter(a => a.child === child().id);
    return (isChild ? intro('Ai đã đổi quy tắc của em?', 'Em luôn được xem những thay đổi dành cho mình.') : intro('Những thay đổi, cả nhà cùng biết.', 'Chưa đăng nhập máy chủ — đang hiển thị nhật ký mẫu.') + childSelector()) + `<section class="panel notebook">${logs.length ? logs.map(a => `<article class="list-row"><span class="tile-icon">${icon('pencil')}</span><div class="row-content"><div class="between wrap"><h3>${esc(a.action)}</h3><span class="note">${esc(a.at)}</span></div><p class="sub">${esc(a.actor)}</p><div class="audit-value"><del>${esc(a.before)}</del>${icon('arrow')}<strong>${esc(a.after)}</strong></div></div></article>`).join('') : '<p class="empty">Chưa có thay đổi nào.</p>'}</section>`;
  }

  function privacyPage() {
    return intro('Minh bạch để cả nhà an tâm.', 'Con được biết dữ liệu nào được ghi nhận, ai xem được và quy trình xóa dữ liệu 2 bước.') + childSelector() + `<div class="two-col"><section class="panel"><h2>BeDuyAI ghi nhận điều gì?</h2>${[['clock', 'Thời gian sử dụng', 'Giúp theo dõi hạn mức học và chơi.'], ['grid', 'Tên ứng dụng và tên miền', 'Không ghi nội dung bài viết, tin nhắn hay đường dẫn đầy đủ.'], ['message', 'Yêu cầu xin thêm giờ', 'Để bố mẹ và con cùng trao đổi.'], ['history', 'Nhật ký thay đổi quy tắc', 'Con cũng được xem những thay đổi này tại Góc của con.']].map(([i, t, d]) => `<div class="privacy-row">${icon(i)}<div><strong>${t}</strong><p class="note">${d}</p></div></div>`).join('')}<div class="notice">Dữ liệu hoạt động thật tự xóa sau 90 ngày; mọi thao tác xóa đều có nhật ký kiểm toán.</div><a href="#about" class="btn soft section-space">Phiên bản dành cho trẻ ${icon('arrow')}</a></section><section class="panel danger-zone"><h2>Luồng xóa dữ liệu (T3-22)</h2><p class="note section-space">Xóa dữ liệu sự kiện hoặc xóa tài khoản trên SQLite (<code>DELETE /events</code>, <code>DELETE /me</code>). Yêu cầu xác nhận 2 bước nhập <code>XAC NHAN</code>.</p><div class="section-space">${badge(server.authenticated ? 'Đã nối DELETE /events & DELETE /me' : 'Chế độ mô phỏng', server.authenticated ? 'green' : 'yellow')}</div><div class="row wrap section-space"><button class="btn danger" data-action="delete-data" data-scope="events">${icon('trash')} Xóa lịch sử sự kiện</button><button class="btn danger small" data-action="delete-data" data-scope="account">Xóa tài khoản</button></div><p class="note section-space">Thao tác xóa lịch sử sự kiện sẽ ghi dòng <code>events_deleted</code> vào Nhật ký kiểm toán.</p></section></div><section class="panel section-space"><h2>7 trường sự kiện đang lưu trong SQLite</h2><div class="table-wrap section-space"><table><thead><tr><th>Trường</th><th>Mục đích</th><th>Thời hạn</th><th>Ai xem</th></tr></thead><tbody>${[['ts', 'Thời điểm UTC ISO 8601'], ['device_id', 'Xác định thiết bị'], ['child_id', 'Gắn hồ sơ của con'], ['type', '9 loại sự kiện'], ['subject', 'Tên ứng dụng hoặc tên miền'], ['duration_sec', 'Thời lượng sử dụng'], ['policy_id', 'Phiên bản quy tắc áp dụng']].map(([f, p]) => `<tr><td><code>${f}</code></td><td>${p}</td><td>90 ngày</td><td>Phụ huynh sở hữu &amp; trẻ</td></tr>`).join('')}</tbody></table></div></section>`;
  }

  function ring(kind = 'big') {
    const q = Math.max(quota(), 1), rem = remaining(), lit = Math.round(Math.min(1, rem / q) * 12), tired = rem === 0;
    const rays = (cls) => Array.from({ length: 12 }, (_, i) => { const a = i * Math.PI / 6, x = r => (120 + Math.sin(a) * r).toFixed(1), y = r => (120 - Math.cos(a) * r).toFixed(1); return `<line class="${cls}${i < lit ? '' : ' off'}" style="--i:${i}" x1="${x(84)}" y1="${y(84)}" x2="${x(108)}" y2="${y(108)}"/>`; }).join('');
    const face = tired
      ? '<path class="sun-line" d="M93 112h16M131 112h16"/><path class="sun-line" d="M108 140h24"/>'
      : '<circle class="sun-eye" cx="101" cy="112" r="5.5"/><circle class="sun-eye" cx="139" cy="112" r="5.5"/><circle class="sun-cheek" cx="88" cy="130" r="8"/><circle class="sun-cheek" cx="152" cy="130" r="8"/><path class="sun-line" d="M102 133q18 20 36 0"/>';
    return `<div class="sun-clock ${kind}" role="img" aria-label="Còn ${rem} trên ${q} phút hôm nay"><svg viewBox="0 0 240 240" aria-hidden="true">${rays('ray-o')}${rays('ray')}<circle class="sun-body" cx="120" cy="120" r="64"/>${face}</svg><div class="sun-number"><strong>${rem}</strong><span>${tired ? 'phút, mình nghỉ nhé' : 'phút còn lại hôm nay'}</span></div></div>`;
  }

  function childShell(content) {
    const isChildRole = server.authenticated && server.role === 'child';
    const rightBtn = isChildRole
      ? `<button type="button" class="btn secondary small" data-action="logout">${icon('logOut')} Đăng xuất</button>`
      : `<a href="#dashboard" class="btn secondary small">Góc bố mẹ ${icon('arrow')}</a>`;
    return `<div class="child-shell"><header class="child-header">${logo()}<div class="row"><span class="badge green"><i class="dot live"></i>${isChildRole ? esc(server.email) : 'Minh bạch v' + (server.authenticated ? server.policy.policy_version : 0)}</span>${rightBtn}</div></header><div class="gingham-strip" aria-hidden="true"></div><nav class="child-subnav"><a href="#child" class="btn ${route === 'child' ? 'soft' : 'text'} small">Hôm nay</a><a href="#child-report" class="btn ${route === 'child-report' ? 'soft' : 'text'} small">Hôm nay em đã dùng gì?</a><a href="#child-audit" class="btn ${route === 'child-audit' ? 'soft' : 'text'} small">Ai đổi quy tắc?</a><a href="#about" class="btn ${route === 'about' ? 'soft' : 'text'} small">Phần mềm làm gì?</a></nav><main id="main">${content}</main>${isChildRole ? '' : demoTools()}<div class="transparency">${icon('heart')} Em và bố mẹ cùng xem được các quy tắc${server.authenticated ? ' thật từ máy chủ' : ' (đang xem bản mẫu)'}.</div></div>`;
  }

  function childPage() {
    if (server.authenticated && server.role === 'child' && server.childToday) {
      const ct = server.childToday;
      const usedCaption = ct.used_minutes !== null && ct.used_minutes !== undefined
        ? `Đã dùng <strong>${ct.used_minutes} / ${ct.limit_minutes} phút</strong>`
        : `Giới hạn hôm nay: <strong>${ct.limit_minutes} phút</strong> · <em>Chờ máy gửi số phút đã dùng</em>`;
      return `<div class="child-intro"><p class="tag"><span class="tag-avatar">🌞</span>Góc của em</p><h1>Chào em, hôm nay mình học và chơi nhé!</h1><p>Bố mẹ đặt giới hạn hôm nay là <strong>${ct.limit_minutes} phút</strong>. Mọi thay đổi của bố mẹ em đều xem được ở mục <strong>Ai đổi quy tắc?</strong>.</p></div><section class="child-hero"><div><div class="sun-clock big" role="img" aria-label="Giới hạn ${ct.limit_minutes} phút hôm nay"><svg viewBox="0 0 240 240" aria-hidden="true"><circle class="sun-body" cx="120" cy="120" r="64"/><circle class="sun-eye" cx="101" cy="112" r="5.5"/><circle class="sun-eye" cx="139" cy="112" r="5.5"/><circle class="sun-cheek" cx="88" cy="130" r="8"/><circle class="sun-cheek" cx="152" cy="130" r="8"/><path class="sun-line" d="M102 133q18 20 36 0"/></svg><div class="sun-number"><strong>${ct.limit_minutes}</strong><span>phút được dùng hôm nay</span></div></div><p class="time-caption">${usedCaption}</p></div><div class="hero-art-wrap">${art()}<span class="art-sticker">Mình cùng xem một quy tắc!</span></div></section><div class="child-actions"><a href="#child-report" class="btn">${icon('chart')} Hôm nay em đã dùng gì?</a><a href="#child-audit" class="btn secondary">${icon('history')} Ai đổi quy tắc?</a></div>`;
    }
    const c = child(), d = device(), sc = state.scenario;
    let alert = '';
    if (d?.locked || sc === 'outside' || remaining() === 0 || sc === 'grace') {
      const title = d?.locked ? 'Mình tạm nghỉ một chút nhé.' : sc === 'outside' ? 'Bây giờ là giờ nghỉ của em.' : sc === 'grace' ? 'Em có 60 giây để lưu bài.' : 'Hôm nay mình đã dùng đủ thời gian rồi.';
      alert = `<section class="child-alert">${icon('lock')}<h2>${title}</h2><p>${sc === 'grace' ? 'Khoảng ân hạn đang được minh họa.' : 'Bố mẹ và em có thể cùng trao đổi để sắp xếp thời gian.'}</p><button class="btn" data-action="ask-time">Xin thêm thời gian</button></section>`;
    } else if (['warn10', 'warn5', 'warn1'].includes(sc)) {
      alert = `<section class="child-alert"><h2>Còn ${sc.slice(4)} phút nữa, em nhớ lưu bài nhé!</h2></section>`;
    }
    const blockedDomains = serverBlockedDomains();
    const myRequests = server.authenticated
      ? serverRequests()
      : state.requests.filter(r => r.child === c.id);
    return `<div class="child-intro"><p class="tag"><span class="tag-avatar">${c.emoji}</span>Góc của ${esc(c.name)}</p><h1>Chào ${esc(c.name)}, hôm nay mình học và chơi nhé!</h1><p>Quy tắc hiện tại: giới hạn <strong>${quota()} phút/ngày</strong>${blockedDomains.length ? `, đang tạm chặn ${blockedDomains.length} tên miền (${esc(blockedDomains.slice(0, 3).join(', '))}${blockedDomains.length > 3 ? '…' : ''})` : ''}.</p></div>${alert}<section class="child-hero"><div>${ring()}<p class="time-caption">Đã dùng <strong>${used()} / ${quota()} phút</strong></p></div><div class="hero-art-wrap">${art()}<span class="art-sticker">Mình cùng xem một quy tắc!</span></div></section>${scheduleStrip(true)}<div class="child-actions"><button class="btn" data-action="ask-time">${icon('clock')} Xin thêm giờ</button><a href="#child-report" class="btn secondary">${icon('chart')} Hôm nay em đã dùng gì</a></div><section class="panel section-space"><div class="between"><h2>Lời nhắn của em</h2>${icon('message')}</div>${myRequests.length ? myRequests.map(r => server.authenticated ? `<div class="list-row"><div><strong>${esc(r.subject)}</strong><p class="note">Gửi lúc ${fmtTime(r.ts)} · Thiết bị ${esc(r.device_id)}</p></div>${badge(r.handled ? 'Bố mẹ đã cho thêm +15 phút' : 'Đang chờ bố mẹ phản hồi', r.handled ? 'green' : 'yellow')}</div>` : `<div class="list-row"><div><strong>Xin thêm ${r.minutes} phút</strong><p class="note">${esc(r.reason)}</p></div>${badge(r.status === 'pending' ? 'Bố mẹ chưa trả lời' : r.status === 'approved' ? 'Đã duyệt' : 'Để lúc khác nhé', r.status === 'approved' ? 'green' : r.status === 'rejected' ? 'peach' : 'yellow')}</div>`).join('') : '<p class="note section-space">Khi cần thêm thời gian, em có thể viết lời nhắn gửi bố mẹ.</p>'}</section>`;
  }

  function aboutPage() {
    return `<div class="reading-width"><div class="child-intro"><p class="eyebrow">Em có quyền được biết</p><h1>Chào em, mình là BeDuyAI.</h1><p>Mình giúp cả nhà cùng sắp xếp giờ dùng máy tính một cách minh bạch.</p></div><div class="panel section-space">${[['clock', 'Mình đếm thời gian dùng máy.', 'Để em biết lúc nào học, chơi và nghỉ ngơi.'], ['eye', 'Mình luôn xuất hiện công khai.', 'Sản phẩm không có chế độ hoạt động bí mật.'], ['book', 'Em xem được báo cáo và quy tắc.', 'Cùng bố mẹ nhìn lại những ứng dụng, tên miền và thời gian đã dùng.'], ['lock', 'Mình không đọc tin nhắn hay chụp màn hình.', 'Mình chỉ ghi nhận 7 trường sự kiện cần thiết.'], ['message', 'Em có thể lên tiếng.', 'Nếu cần thêm thời gian hoặc chưa hiểu lý do tạm dừng, em hãy hỏi bố mẹ.']].map(([i, t, d]) => `<div class="privacy-row">${icon(i)}<div><h3>${t}</h3><p class="note">${d}</p></div></div>`).join('')}<a href="#child" class="btn section-space">Về góc của em ${icon('arrow')}</a></div></div>`;
  }

  function settingsPage() {
    return intro('Tài khoản phụ huynh.', server.authenticated ? `Đang đăng nhập máy chủ với email ${esc(server.email)}.` : 'Đăng nhập để kết nối dữ liệu thật từ FastAPI.') + `<div class="two-col"><section class="panel"><h2>Phiên đăng nhập hiện tại</h2>${server.authenticated ? `<p class="section-space">Email: <strong>${esc(server.email)}</strong></p><p class="note">Cookie phiên <code>HttpOnly</code>, <code>SameSite=Lax</code>, thời hạn 12 giờ.</p><button class="btn danger section-space" data-action="logout">${icon('logOut')} Đăng xuất (POST /logout)</button>` : `<p class="note section-space">Bạn chưa đăng nhập máy chủ.</p><a href="#login" class="btn section-space">Đăng nhập / Đăng ký ngay ${icon('arrow')}</a>`}</section><section class="panel"><h2>Bảo mật đã triển khai trên máy chủ</h2><div class="requirement-list">${['Mật khẩu băm bằng Argon2id (có salt) trong SQLite.', 'Phiên đăng nhập: Cookie HttpOnly, SameSite=Lax, hạn 12 giờ; đăng xuất hủy phiên phía máy chủ.', 'Phân quyền: phụ huynh chỉ xem và gửi sự kiện cho thiết bị thuộc về mình (403 nếu sai).', 'Nhật ký kiểm toán ghi đăng nhập, gán thiết bị, sửa chính sách.'].map(t => `<div class="requirement">${icon('lock')}<span>${t}</span></div>`).join('')}</div></section></div>`;
  }

  function loginPage() {
    const isReg = authTab === 'register';
    return `<main id="main" class="login-box panel">${logo()}<div class="tabs"><button type="button" class="tab ${!isReg ? 'active' : ''}" data-action="auth-tab" data-tab="login">Đăng nhập</button><button type="button" class="tab ${isReg ? 'active' : ''}" data-action="auth-tab" data-tab="register">Đăng ký</button></div><h1>${isReg ? 'Tạo tài khoản phụ huynh' : 'Chào bố mẹ, mình bắt đầu nhé.'}</h1><p class="note">${isReg ? 'Tạo tài khoản thật lưu trên SQLite (POST /register) với Argon2id.' : 'Đăng nhập vào máy chủ FastAPI (POST /login) để đặt quota và xem báo cáo thật.'}</p><form id="login-form" novalidate><div class="field"><label for="email">Email</label><input id="email" name="email" type="email" autocomplete="username" placeholder="me@test.com" required></div><div class="field"><label for="password">Mật khẩu</label><input id="password" name="password" type="password" autocomplete="${isReg ? 'new-password' : 'current-password'}" placeholder="••••••••" required></div><div class="error" id="login-error" role="alert"></div><button type="submit" class="btn" style="width:100%">${isReg ? 'Đăng ký &amp; Vào Dashboard' : 'Đăng nhập'} ${icon('arrow')}</button></form><div class="between section-space"><a href="#home" class="btn text small">Về trang giới thiệu</a><a href="#dashboard" class="btn text small">Xem thử bản mẫu (chưa đăng nhập)</a></div></main>`;
  }

  function requirementsPage() {
    return intro('Bản đồ yêu cầu đồ án.', 'Đối chiếu tiến độ giữa Backend (Trình), Web (Duy) và Agent (Trí).') + `<div class="notice">Chi tiết phân tích mã nguồn <code>dist/app.js</code> và bảng dữ liệu giả/thật nằm tại <code>docs/DUY-NHIEM-VU.md</code>.</div><div class="two-col section-space"><section class="panel"><h2>Đã nối API thật (Tuần 2)</h2><p class="note section-space">Đăng ký/đăng nhập (<code>/register</code>, <code>/login</code>, <code>/logout</code>, <code>/me</code>), Quota &amp; tên miền chặn (<code>GET/PUT /policy</code>), Gán &amp; xem thiết bị (<code>POST/GET /devices</code>), Sự kiện &amp; báo cáo (<code>GET/POST /events</code>), Nhật ký kiểm toán (<code>GET /audit</code>).</p></section><section class="panel"><h2>Chờ Backend Tuần 3–4</h2><p class="note section-space">Lịch tuần trong <code>/policy</code>, ghép đôi mã 8 ký tự (<code>/enroll</code>), lưu <code>/heartbeat</code> báo Online/Offline, WebSocket + <code>/commands</code> cho lệnh khẩn &lt; 5s, và các endpoint <code>DELETE</code>.</p></section></div>`;
  }

  function adminPage() {
    return intro('Trạng thái máy chủ.', 'Thông tin tổng quan từ phiên kết nối hiện tại.') + `<div class="stats">${[['Kết nối API', server.healthOk ? 'OK' : 'Lỗi'], ['Thiết bị đã gán', server.devices.length], ['Sự kiện đã tải', server.events.length]].map(([t, n]) => `<div class="stat"><div class="stat-top">${t}</div><div class="stat-value">${n}</div></div>`).join('')}</div>`;
  }

  function demoTools() {
    return `<details class="demo-tools" data-demo ${demoOpen ? 'open' : ''}><summary>${icon('settings')} Công cụ kiểm tra &amp; trạng thái minh họa</summary><div class="row"><label for="scenario">Tình huống góc của con:</label><select id="scenario" style="max-width:240px">${[['normal', 'Bình thường'], ['warn10', 'Nhắc còn 10 phút'], ['warn5', 'Nhắc còn 5 phút'], ['warn1', 'Nhắc còn 1 phút'], ['grace', 'Ân hạn 60 giây'], ['outside', 'Ngoài lịch cho phép']].map(([v, t]) => `<option value="${v}" ${state.scenario === v ? 'selected' : ''}>${t}</option>`).join('')}</select><button class="btn secondary" data-action="sync-now">Đồng bộ lại API</button><button class="btn secondary" data-action="motion">${motionPaused ? 'Bật' : 'Dừng'} chuyển động</button><button class="btn danger" data-action="reset">Đặt lại dữ liệu mẫu cục bộ</button></div><p><a href="#requirements">Bản đồ yêu cầu</a> · <a href="#admin">Trạng thái API</a> · <a href="#login">Đăng nhập</a> · <a href="/docs" target="_blank">Swagger /docs</a></p></details>`;
  }

  function render(animate = false) {
    document.body.classList.toggle('motion-pause', motionPaused);
    if (server.authenticated && server.role === 'child' && !['child', 'child-report', 'child-audit', 'about'].includes(route)) {
      route = 'child';
    }
    const routes = { home, dashboard, profiles, schedule: schedulePage, apps: appsPage, web: webPage, requests: requestsPage, reports: reportsPage, audit: auditPage, privacy: privacyPage, account: settingsPage, requirements: requirementsPage, admin: adminPage };
    let content;
    if (route === 'login') content = loginPage();
    else if (['child', 'child-report', 'child-audit', 'about'].includes(route)) content = childShell(route === 'child' ? childPage() : route === 'child-report' ? reportsPage(true) : route === 'child-audit' ? auditPage(true) : aboutPage());
    else if (route === 'home') content = home();
    else if (routes[route]) content = shell(routes[route]());
    else content = shell(intro('Trang này chưa có.', 'Mình cùng trở lại góc gia đình nhé.', '<a href="#dashboard" class="btn">Về tổng quan</a>'));
    $('#app').innerHTML = content;
    if (animate && !motionPaused) $('#main')?.classList.add('route-enter');
    document.title = `${names[route] || (route.startsWith('child') ? 'Góc của con' : route === 'home' ? 'Cùng con, từng phút vui' : 'Đăng nhập')} · BeDuyAI`;
    bindSchedule();
  }

  /* =================================================================
   * 3. DIALOG VÀ CÁC HÀNH ĐỘNG (NỐI API THẬT + HIỆN LỖI)
   * ================================================================= */
  const modal = $('#modal');
  function openModal(title, body) {
    clearInterval(pairingTimer);
    modal.innerHTML = `<div class="modal-header"><h2 id="modal-title">${title}</h2><button type="button" class="icon-btn" data-action="close-modal" aria-label="Đóng">${icon('close')}</button></div>${body}`;
    if (!modal.open) modal.showModal();
  }
  function closeModal() { modal.close(); clearInterval(pairingTimer); }
  function confirmModal(title, desc, label, action) {
    openModal(title, `<p class="note">${desc}</p><div class="modal-actions"><button class="btn secondary" data-action="close-modal">Để sau</button><button class="btn danger" id="confirm-action">${label}</button></div>`);
    $('#confirm-action').onclick = () => { closeModal(); action(); };
  }

  function askTime() {
    openModal('Con muốn thêm chút thời gian', `<p class="note">Viết một lời nhắn để bố mẹ hiểu điều con cần nhé.</p><form id="request-form" novalidate><div class="minutes-options">${[15, 30, 45].map((n, i) => `<button type="button" class="${i === 0 ? 'active' : ''}" data-minutes="${n}">+${n} phút</button>`).join('')}</div><input type="hidden" name="minutes" value="15"><div class="field"><label for="request-reason">Con muốn làm gì thêm?</label><textarea id="request-reason" name="reason" maxlength="200" placeholder="Con muốn làm xong bài vẽ…"></textarea></div><div class="error" id="request-error" role="alert"></div><div class="modal-actions"><button class="btn secondary" type="button" data-action="close-modal">Để sau</button><button class="btn" type="submit">Gửi yêu cầu ${icon('arrow')}</button></div></form>`);
  }

  function addChildModal() {
    openModal('Một bạn nhỏ mới của gia đình', `<form id="add-child-form"><div class="field"><label for="new-name">Tên của con</label><input id="new-name" name="name" maxlength="30" required></div><div class="field"><label for="new-age">Tuổi</label><input id="new-age" type="number" name="age" value="8" min="1" max="17" required></div><div class="modal-actions"><button type="button" class="btn secondary" data-action="close-modal">Để sau</button><button type="submit" class="btn">Thêm hồ sơ</button></div></form>`);
  }

  async function pairingModal() {
    if (!server.authenticated) {
      openModal('Kết nối máy của con', `<p class="note">Bạn cần đăng nhập tài khoản phụ huynh để tạo mã ghép đôi thật từ máy chủ (<code>POST /pairing-codes</code>).</p><div class="modal-actions"><button type="button" class="btn secondary" data-action="close-modal">Đóng</button><a href="#login" class="btn">Đăng nhập ngay ${icon('arrow')}</a></div>`);
      return;
    }
    openModal('Kết nối máy của con', `<p class="note">Đang tạo mã ghép đôi 8 ký tự từ máy chủ (<code>POST /pairing-codes</code>)…</p>`);
    try {
      const res = await api('/pairing-codes', { method: 'POST' });
      const ttlSec = Number(res.expires_in_sec) || 600;
      const fmtCountdown = (sec) => `${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, '0')}`;
      pairing = { code: res.code, expires: Date.now() + ttlSec * 1000 };
      openModal('Kết nối máy của con', `<p class="note">Nhập mã này vào Agent trên máy tính của con (gọi <code>POST /enroll</code>). Mã chỉ dùng được <strong>1 lần</strong>.</p><div class="token-code">${esc(pairing.code)}</div><p class="note" style="text-align:center">Mã còn hiệu lực <strong id="pair-countdown">${fmtCountdown(ttlSec)}</strong></p><div class="modal-actions"><button type="button" class="btn secondary small" data-action="copy-pair-code">Sao chép mã</button><button type="button" class="btn secondary small" data-action="pair">Tạo mã mới</button><button type="button" class="btn small" data-action="pair-done">Đã ghép xong · Làm mới</button></div>`);
      pairingTimer = setInterval(() => {
        const s = Math.max(0, Math.ceil((pairing.expires - Date.now()) / 1000));
        const el = $('#pair-countdown');
        if (el) el.textContent = s ? fmtCountdown(s) : 'Đã hết hạn';
        if (!s) clearInterval(pairingTimer);
      }, 1000);
      api('/audit').then(rows => { server.audit = rows; }).catch(() => {});
    } catch (err) {
      openModal('Kết nối máy của con', `<p class="note">Không tạo được mã ghép đôi từ máy chủ.</p><div class="error" id="pair-error" role="alert">${esc(err.message)}</div><div class="modal-actions"><button type="button" class="btn secondary" data-action="close-modal">Đóng</button><button type="button" class="btn" data-action="pair">Thử lại</button></div>`);
    }
  }

  function domainModal(index = null) {
    const d = index !== null ? child().domains[index] : null;
    openModal(d ? 'Sửa quy tắc tên miền' : 'Thêm tên miền bị chặn (PUT /policy)', `<form id="domain-form" data-index="${index ?? ''}" novalidate><div class="field"><label for="new-domain">Tên miền, không có https:// hay đường dẫn</label><input id="new-domain" name="domain" value="${esc(d?.domain || '')}" placeholder="games.example.net" maxlength="253" required></div><div class="error" id="domain-error" role="alert"></div><div class="modal-actions"><button class="btn" type="submit">Lưu vào chính sách</button></div></form>`);
  }

  function normalizeDomain(s) {
    let value = s.trim().toLowerCase().replace(/\.$/, '');
    if (value.includes('://') || /[\s/:?#@]/.test(value) || !value.includes('.')) return null;
    try { value = new URL('https://' + value).hostname; } catch { return null; }
    return /^(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$/.test(value) ? value : null;
  }

  function exportFile(filename, content, type) {
    const url = URL.createObjectURL(new Blob([content], { type }));
    const a = document.createElement('a');
    a.href = url; a.download = filename; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast(`Đã xuất tệp ${filename}`);
  }

  async function saveServerPolicy(limitMinutes, blockedDomains, extra = {}) {
    const updated = await api('/policy', {
      method: 'PUT',
      body: JSON.stringify({
        daily_limit_minutes: limitMinutes,
        blocked_domains: blockedDomains,
        ...extra,
      }),
    });
    server.policy = updated;
    server.audit = await api('/audit');
    return updated;
  }

  const actions = {
    menu: () => { menuOpen = !menuOpen; render(); },
    motion: () => { motionPaused = !motionPaused; try { localStorage.setItem('beduyai-motion', motionPaused ? 'paused' : 'on'); } catch {} render(); },
    'close-modal': closeModal,
    'dismiss-error': () => { server.bannerError = ''; render(); },
    'sync-now': async () => { await syncFromServer(true); toast('Đã làm mới dữ liệu từ máy chủ.'); },
    'auth-tab': el => { authTab = el.dataset.tab; render(); },
    'select-child': el => { state.selected = el.dataset.id; save(); render(); },
    'add-child': addChildModal,
    chart: el => { chartPeriod = el.dataset.value; render(); },
    'report-period': el => { reportPeriod = el.dataset.value; render(); },
    'request-filter': el => { requestFilter = el.dataset.value; render(); },
    'ask-time': askTime,
    'test-quota-422': () => {
      const inp = $('#weekday');
      if (inp) inp.value = '5000';
      $('#quota-form')?.requestSubmit();
    },
    'remove-server-domain': async el => {
      const dom = el.dataset.domain;
      const next = (server.policy.blocked_domains || []).filter(d => d !== dom);
      try {
        const up = await saveServerPolicy(server.policy.daily_limit_minutes, next);
        render();
        toast(`Đã bỏ chặn ${dom} · Chính sách v${up.policy_version}`);
      } catch (err) {
        const errBox = $('#web-error');
        if (errBox) errBox.textContent = err.message;
        toast(err.message);
      }
    },
    'approve-real-req': async el => {
      try {
        await api('/events', {
          method: 'POST',
          body: JSON.stringify({
            ts: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'),
            device_id: el.dataset.device,
            child_id: el.dataset.child || 'an',
            type: 'override_granted',
            subject: '+15m_by_parent',
            duration_sec: 900,
            policy_id: String(server.policy.policy_version),
          }),
        });
        await syncFromServer(true);
        celebrate();
        toast('Đã ghi sự kiện cho thêm +15 phút lên máy chủ (đẩy tức thời <5s chờ WebSocket Tuần 3).');
      } catch (err) {
        toast(err.message);
      }
    },
    'send-sample-request': async () => {
      if (!server.authenticated || !server.devices.length) {
        toast('Hãy đăng nhập và gán ít nhất 1 thiết bị ở mục Hồ sơ & thiết bị trước.');
        return;
      }
      try {
        await api('/events', {
          method: 'POST',
          body: JSON.stringify({
            ts: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'),
            device_id: server.devices[0].device_id,
            child_id: child().id,
            type: 'unlock_request',
            subject: 'Con muốn làm xong bài vẽ (+15 phút)',
            duration_sec: 0,
            policy_id: String(server.policy.policy_version),
          }),
        });
        await syncFromServer(true);
        toast('Đã nhận 1 yêu cầu xin thêm giờ thật từ POST /events!');
      } catch (err) {
        server.bannerError = err.message;
        render();
      }
    },
    'seed-events': async () => {
      if (!server.authenticated || !server.devices.length) {
        toast('Hãy đăng nhập và gán ít nhất 1 thiết bị ở mục Hồ sơ & thiết bị trước.');
        return;
      }
      const devId = server.devices[0].device_id;
      const polId = String(server.policy.policy_version);
      const baseSec = Math.floor(Date.now() / 1000);
      const samples = [
        { offset: 4, type: 'app_start', subject: 'mspaint.exe', duration_sec: 1200 },
        { offset: 3, type: 'domain_query', subject: 'example.edu', duration_sec: 300 },
        { offset: 2, type: 'blocked_domain', subject: 'games.example.net', duration_sec: 0 },
        { offset: 1, type: 'quota_warning', subject: 'con_10_phut', duration_sec: 0 },
        { offset: 0, type: 'unlock_request', subject: 'Con xin them 15 phut lam bai tap', duration_sec: 0 },
      ];
      try {
        for (const s of samples) {
          const ts = new Date((baseSec - s.offset) * 1000).toISOString().replace(/\.\d{3}Z$/, 'Z');
          await api('/events', {
            method: 'POST',
            body: JSON.stringify({ ts, device_id: devId, child_id: 'an', type: s.type, subject: s.subject, duration_sec: s.duration_sec, policy_id: polId }),
          });
        }
        await syncFromServer(true);
        toast('Đã gửi 5 sự kiện thật vào SQLite và cập nhật báo cáo!');
      } catch (err) {
        const box = $('#send-event-error');
        if (box) box.textContent = err.message;
        toast(err.message);
      }
    },
    approve: el => { const r = state.requests.find(r => r.id === el.dataset.id && r.child === child().id); if (!r || r.status !== 'pending') return; r.status = 'approved'; child().bonus += r.minutes; save(); render(); toast('Đã duyệt trong chế độ mẫu.'); },
    reject: el => { const r = state.requests.find(r => r.id === el.dataset.id && r.child === child().id); if (!r || r.status !== 'pending') return; r.status = 'rejected'; save(); render(); toast('Đã phản hồi trong chế độ mẫu.'); },
    command: el => { toast(`Lệnh "${el.dataset.command}" cần /commands + WebSocket ở Tuần 3 của Trình.`); },
    'copy-pair-code': async () => {
      if (!pairing?.code) return;
      try {
        await navigator.clipboard.writeText(pairing.code);
        toast(`Đã sao chép mã ${pairing.code}`);
      } catch {
        toast(`Mã ghép đôi: ${pairing.code}`);
      }
    },
    'pair-done': async () => {
      closeModal();
      await syncFromServer(true);
      toast('Đã cập nhật danh sách thiết bị từ máy chủ.');
    },
    'revoke-real-device': el => {
      const devId = el.dataset.id;
      confirmModal(
        'Thu hồi thiết bị ' + esc(devId) + '?',
        'Xóa thiết bị và sự kiện liên quan khỏi SQLite (DELETE /devices/' + esc(devId) + '), đồng thời ghi vào nhật ký kiểm toán.',
        'Thu hồi thiết bị',
        async () => {
          try {
            await api('/devices/' + encodeURIComponent(devId), { method: 'DELETE' });
            await syncFromServer(true);
            toast(`Đã thu hồi thiết bị "${devId}".`);
          } catch (err) {
            toast(err.message);
          }
        }
      );
    },
    'save-schedule': async () => {
      const c = child();
      $$('.slot').forEach(el => { c.schedule[+el.dataset.day][+el.dataset.slot] = el.getAttribute('aria-pressed') === 'true'; });
      try { localStorage.setItem(SCHEDULE_STORAGE, JSON.stringify(c.schedule)); } catch {}
      save();
      if (server.authenticated) {
        try {
          const up = await saveServerPolicy(
            server.policy.daily_limit_minutes,
            server.policy.blocked_domains || [],
            { schedule: c.schedule }
          );
          render();
          toast(`Đã lưu lịch tuần lên máy chủ · Chính sách v${up.policy_version}`);
          return;
        } catch (err) {
          toast(err.message);
          return;
        }
      }
      render();
      toast('Đã lưu bản nháp lịch tuần cục bộ.');
    },
    'schedule-preset': el => {
      $$('.slot').forEach(s => { const on = el.dataset.value === 'school' && +s.dataset.slot >= 12 && +s.dataset.slot < 42; s.classList.toggle('on', on); s.setAttribute('aria-pressed', on); });
      $('#schedule-hint').textContent = 'Lịch đã sửa, chưa lưu.';
    },
    'toggle-app': el => { const a = child().apps[+el.dataset.index]; a.allowed = !a.allowed; save(); render(); toast('Đã đổi trạng thái app mẫu (chờ schema Tuần 3).'); },
    'app-detail': el => { const a = child().apps[+el.dataset.index]; openModal(esc(a.name), `<p class="note">${a.allowed ? 'Ứng dụng được cho phép (mẫu).' : 'Ứng dụng bị chặn (mẫu).'}</p><p class="section-space"><code>${esc(a.process)}</code></p><div class="modal-actions"><button class="btn" data-action="close-modal">Đã hiểu</button></div>`); },
    'toggle-domain': el => { const d = child().domains[+el.dataset.index]; d.allowed = !d.allowed; save(); render(); },
    'toggle-group': el => { const c = child(), g = state.groups[+el.dataset.index]; c.groupRules ||= {}; c.groupRules[g] = !(c.groupRules[g] ?? (+el.dataset.index < 2)); save(); render(); },
    'safe-search': () => { child().safeSearch = !child().safeSearch; save(); render(); },
    'add-domain': () => domainModal(),
    'edit-domain': el => domainModal(+el.dataset.index),
    pair: pairingModal,
    informed: () => { child().informed = true; save(); render(); toast('Đã ghi nhận.'); },
    'delete-child-account': async el => {
      try {
        await api(`/child-accounts/${encodeURIComponent(el.dataset.id)}`, { method: 'DELETE' });
        await syncFromServer(true);
        toast('Đã xóa tài khoản của con.');
      } catch (err) {
        toast(err.message);
      }
    },
    'delete-data': el => {
      const scope = el.dataset.scope || 'events';
      const desc = scope === 'account'
        ? 'Xóa toàn bộ tài khoản, thiết bị, chính sách và nhật ký trên SQLite (DELETE /me).'
        : 'Xóa toàn bộ lịch sử sự kiện của các thiết bị thuộc tài khoản này trên SQLite (DELETE /events), giữ nguyên chính sách.';
      openModal('Xác nhận 2 bước: Xóa dữ liệu minh bạch', `<p class="note">${desc}</p><form id="delete-confirm-form" data-scope="${esc(scope)}" class="section-space" novalidate><div class="field"><label for="delete-confirm-word">Nhập chính xác chữ <code>XAC NHAN</code> để tiếp tục:</label><input id="delete-confirm-word" name="confirm" placeholder="XAC NHAN" required></div><div class="error" id="delete-confirm-error" role="alert"></div><div class="modal-actions"><button type="button" class="btn secondary" data-action="close-modal">Hủy</button><button type="submit" class="btn danger">Xác nhận xóa</button></div></form>`);
    },
    logout: async () => {
      await api('/logout', { method: 'POST' }).catch(() => {});
      server.authenticated = false;
      server.email = '';
      server.devices = [];
      server.events = [];
      server.audit = [];
      location.hash = 'login';
      render();
      toast('Đã đăng xuất và hủy phiên trên máy chủ.');
    },
    'export-events': () => {
      const data = server.authenticated ? server.events : state.events;
      exportFile('BeDuyAI-su-kien.json', JSON.stringify(data, null, 2), 'application/json');
    },
    'export-csv': () => {
      if (server.authenticated) {
        const header = ['ts', 'device_id', 'child_id', 'type', 'subject', 'duration_sec', 'policy_id'];
        const rows = [header, ...server.events.map(e => header.map(k => e[k] ?? ''))];
        exportFile('BeDuyAI-su-kien-that.csv', '\uFEFF' + rows.map(r => r.map(v => '"' + String(v).replace(/"/g, '""') + '"').join(',')).join('\r\n'), 'text/csv;charset=utf-8');
      } else {
        exportFile('BeDuyAI-bao-cao-mau.csv', '\uFEFF"Tre","Phut"\r\n"' + child().name + '",' + used(), 'text/csv;charset=utf-8');
      }
    },
    reset: () => confirmModal('Đặt lại dữ liệu mẫu cục bộ?', 'Khôi phục dữ liệu mẫu trên trình duyệt (không ảnh hưởng SQLite trên máy chủ).', 'Đặt lại', () => { state = initial(); state.children.forEach(prepareChild); save(); render(); toast('Đã khôi phục dữ liệu mẫu.'); }),
  };

  document.addEventListener('click', e => {
    const scroll = e.target.closest('[data-scroll]');
    if (scroll) { e.preventDefault(); document.getElementById(scroll.dataset.scroll)?.scrollIntoView({ behavior: motionPaused ? 'instant' : 'smooth' }); return; }
    const el = e.target.closest('[data-action]');
    if (el) { e.preventDefault(); actions[el.dataset.action]?.(el); }
    const min = e.target.closest('[data-minutes]');
    if (min) { $$('[data-minutes]', modal).forEach(x => x.classList.toggle('active', x === min)); $('[name=minutes]', modal).value = min.dataset.minutes; }
  });

  modal.addEventListener('click', e => {
    if (e.target === modal) {
      const r = modal.getBoundingClientRect();
      if (e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom) closeModal();
    }
  });
  modal.addEventListener('close', () => clearInterval(pairingTimer));

  document.addEventListener('input', e => {
    if (e.target.id === 'app-search') { appFilter = e.target.value; $('#app-list').innerHTML = appRows(); }
    if (e.target.id === 'domain-search') { domainFilter = e.target.value; $('#domain-list').innerHTML = domainRows(); }
  });
  document.addEventListener('toggle', e => { if (e.target.matches('details[data-demo]')) demoOpen = e.target.open; }, true);
  document.addEventListener('change', e => {
    if (e.target.id === 'scenario') { state.scenario = e.target.value; save(); render(); }
    if (e.target.id === 'event-type-filter') { eventTypeFilter = e.target.value; render(); }
    if (e.target.id === 'event-device-filter') { eventDeviceFilter = e.target.value; render(); }
  });

  document.addEventListener('submit', async e => {
    const form = e.target;
    if (!form.id) return;
    e.preventDefault();
    const f = new FormData(form);

    // 1. Đăng nhập / Đăng ký (T2-21)
    if (form.id === 'login-form') {
      const error = $('#login-error');
      const email = String(f.get('email') || '').trim();
      const password = String(f.get('password') || '');
      if (!email || !password) {
        error.textContent = 'Vui lòng nhập đầy đủ email và mật khẩu.';
        return;
      }
      error.textContent = '';
      try {
        const payload = JSON.stringify({ email, password });
        if (authTab === 'register') {
          await api('/register', { method: 'POST', body: payload });
        }
        await api('/login', { method: 'POST', body: payload });
        await syncFromServer(false);
        location.hash = server.role === 'child' ? 'child' : 'dashboard';
        render(true);
        toast(authTab === 'register' ? 'Đã đăng ký và đăng nhập thành công!' : 'Đã đăng nhập máy chủ!');
      } catch (err) {
        error.textContent = err.message;
      }
      return;
    }

    // 2b. Tạo tài khoản cho con (POST /child-accounts)
    if (form.id === 'create-child-account-form') {
      const errEl = $('#child-acc-error');
      errEl.textContent = '';
      const email = String(f.get('email') || '').trim();
      const password = String(f.get('password') || '');
      if (!email || password.length < 10) {
        errEl.textContent = 'Email không được trống và mật khẩu phải có ít nhất 10 ký tự.';
        return;
      }
      try {
        await api('/child-accounts', { method: 'POST', body: JSON.stringify({ email, password }) });
        await syncFromServer(true);
        toast(`Đã tạo tài khoản cho con: ${email}`);
      } catch (err) {
        errEl.textContent = err.message;
      }
      return;
    }

    // 2. Lưu Quota qua PUT /policy & hiện lỗi (T2-21)
    if (form.id === 'quota-form') {
      const errEl = $('#quota-error');
      errEl.textContent = '';
      if (!server.authenticated) {
        errEl.textContent = 'Bạn chưa đăng nhập máy chủ. Hãy đăng nhập để gọi PUT /policy.';
        return;
      }
      const rawWeekday = String(f.get('weekday') ?? '').trim();
      const rawWeekend = String(f.get('weekend') ?? '').trim();
      const dailyLimit = rawWeekday === '' ? -1 : Number(rawWeekday);
      const weekendLimit = rawWeekend === '' ? -1 : Number(rawWeekend);
      try {
        const up = await saveServerPolicy(
          dailyLimit,
          server.policy.blocked_domains || [],
          { weekend_limit_minutes: weekendLimit }
        );
        child().weekend = up.weekend_limit_minutes;
        save();
        render();
        toast(`Đã lưu quota ${up.daily_limit_minutes}p / cuối tuần ${up.weekend_limit_minutes}p · Chính sách v${up.policy_version}`);
      } catch (err) {
        const box = $('#quota-error');
        if (box) box.textContent = err.message;
        toast(err.message);
      }
      return;
    }

    // 3. Gán thiết bị qua POST /devices (T2-21)
    if (form.id === 'bind-device-form') {
      const errEl = $('#bind-device-error');
      errEl.textContent = '';
      if (!server.authenticated) {
        errEl.textContent = 'Vui lòng đăng nhập máy chủ trước khi gán thiết bị.';
        return;
      }
      const devId = String(f.get('device_id') || '').trim();
      if (!devId) { errEl.textContent = 'Hãy nhập mã thiết bị.'; return; }
      try {
        await api('/devices', { method: 'POST', body: JSON.stringify({ device_id: devId }) });
        await syncFromServer(true);
        toast(`Đã gán thiết bị "${devId}" thành công!`);
      } catch (err) {
        const box = $('#bind-device-error');
        if (box) box.textContent = err.message;
      }
      return;
    }

    // 4. Thêm tên miền chặn qua PUT /policy (T2-21)
    if (form.id === 'domain-form') {
      const domain = normalizeDomain(String(f.get('domain') || ''));
      if (!domain) { $('#domain-error').textContent = 'Nhập tên miền hợp lệ, không gồm https:// hoặc đường dẫn.'; return; }
      if (server.authenticated) {
        const cur = [...(server.policy.blocked_domains || [])];
        if (cur.includes(domain)) { $('#domain-error').textContent = 'Tên miền này đã có trong danh sách chặn.'; return; }
        cur.push(domain);
        try {
          const up = await saveServerPolicy(server.policy.daily_limit_minutes, cur);
          closeModal(); render();
          toast(`Đã chặn ${domain} · Chính sách v${up.policy_version}`);
        } catch (err) {
          $('#domain-error').textContent = err.message;
        }
      } else {
        child().domains.push({ domain, group: 'Chưa phân loại', allowed: false });
        save(); closeModal(); render();
      }
      return;
    }

    // 5. Gửi sự kiện thật POST /events (T2-22)
    if (form.id === 'send-event-form') {
      const errEl = $('#send-event-error');
      errEl.textContent = '';
      const ev = {
        ts: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'),
        device_id: String(f.get('device_id') || ''),
        child_id: String(f.get('child_id') || 'an').trim(),
        type: String(f.get('type') || 'app_start'),
        subject: String(f.get('subject') || 'chrome.exe').trim(),
        duration_sec: Number(f.get('duration_sec') || 0),
        policy_id: String(server.policy.policy_version),
      };
      try {
        const res = await api('/events', { method: 'POST', body: JSON.stringify(ev) });
        await syncFromServer(true);
        toast(res.duplicate ? 'Sự kiện bị trùng trong cùng giây, máy chủ bỏ qua.' : 'Đã lưu sự kiện thật vào SQLite!');
      } catch (err) {
        const box = $('#send-event-error');
        if (box) box.textContent = err.message;
      }
      return;
    }

    // 6. Xác nhận xóa dữ liệu 2 bước (T3-22)
    if (form.id === 'delete-confirm-form') {
      const word = String(f.get('confirm') || '').trim();
      if (word !== 'XAC NHAN') {
        $('#delete-confirm-error').textContent = 'Vui lòng nhập chính xác chữ "XAC NHAN".';
        return;
      }
      if (!server.authenticated) {
        child().erased = true; child().used = 0; save(); closeModal(); render();
        toast('Đã xóa dữ liệu mẫu cục bộ.');
        return;
      }
      const scope = form.dataset.scope || 'events';
      try {
        if (scope === 'account') {
          await api('/me', { method: 'DELETE' });
          server.authenticated = false;
          server.email = '';
          server.devices = [];
          server.events = [];
          server.audit = [];
          closeModal();
          location.hash = 'login';
          render();
          toast('Đã xóa toàn bộ tài khoản và dữ liệu trên máy chủ.');
        } else {
          const res = await api('/events', { method: 'DELETE' });
          closeModal();
          await syncFromServer(true);
          toast(`Đã xóa ${res.deleted} sự kiện khỏi SQLite và ghi vào nhật ký kiểm toán!`);
        }
      } catch (err) {
        $('#delete-confirm-error').textContent = err.message;
      }
      return;
    }

    // 7. Các form cục bộ khác (gửi yêu cầu từ góc con, sửa hồ sơ)
    if (form.id === 'request-form') {
      const reason = String(f.get('reason') || '').trim();
      const errEl = $('#request-error');
      if (errEl) errEl.textContent = '';
      if (!reason) {
        if (errEl) errEl.textContent = 'Em hãy viết lời nhắn gửi bố mẹ trước khi bấm gửi.';
        return;
      }
      if (server.authenticated) {
        if (!server.devices.length) {
          if (errEl) errEl.textContent = 'Tài khoản chưa gán thiết bị nào. Vào mục Hồ sơ & thiết bị để gán trước.';
          return;
        }
        try {
          const res = await api('/events', {
            method: 'POST',
            body: JSON.stringify({
              ts: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'),
              device_id: server.devices[0].device_id,
              child_id: child().id,
              type: 'unlock_request',
              subject: `${reason} (+${f.get('minutes')} phút)`,
              duration_sec: 0,
              policy_id: String(server.policy.policy_version),
            }),
          });
          closeModal();
          await syncFromServer(true);
          celebrate();
          toast(res.duplicate ? 'Yêu cầu giống hệt vừa gửi trong cùng giây, máy chủ bỏ qua trùng lặp.' : 'Lời nhắn xin thêm giờ đã gửi lên máy chủ!');
        } catch (err) {
          if (errEl) errEl.textContent = err.message;
          else toast(err.message);
        }
      } else {
        state.requests.unshift({ id: uid(), child: child().id, minutes: Number(f.get('minutes')), reason, status: 'pending', time: new Date().toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit', timeZone: 'Asia/Ho_Chi_Minh' }) });
        save(); closeModal(); render(); celebrate(); toast('Đã gửi lời nhắn (chế độ mẫu).');
      }
      return;
    }

    if (form.id === 'profile-form') {
      const c = child(); c.name = String(f.get('name') || '').trim() || c.name; c.age = Number(f.get('age')) || c.age;
      save(); render(); toast('Đã lưu hồ sơ cục bộ.');
    }
    if (form.id === 'add-child-form') {
      const name = String(f.get('name') || '').trim(); if (!name) return;
      const nc = { id: uid(), name, age: Number(f.get('age')) || 8, emoji: '🧒', color: 'blue', quota: 90, weekend: 120, used: 0, devices: [], erased: true };
      prepareChild(nc); state.children.push(nc); state.selected = nc.id; save(); closeModal(); render(); celebrate();
    }
  });

  function bindSchedule() {
    const grid = $('#schedule-grid'); if (!grid) return;
    let painting = false, target = false, changed = new Set();
    const paint = el => { if (!el?.classList.contains('slot')) return; el.classList.toggle('on', target); el.setAttribute('aria-pressed', target); changed.add(el); $('#schedule-hint').textContent = 'Lịch đã sửa, chưa lưu.'; };
    grid.onpointerdown = e => { if (!e.target.classList.contains('slot') || e.pointerType === 'touch') return; painting = true; target = e.target.getAttribute('aria-pressed') !== 'true'; paint(e.target); e.preventDefault(); };
    grid.onpointerover = e => { if (painting) paint(e.target); };
    grid.onclick = e => { const el = e.target; if (!el.classList.contains('slot')) return; if (changed.has(el)) { changed.clear(); return; } target = el.getAttribute('aria-pressed') !== 'true'; paint(el); changed.clear(); };
    window.onpointerup = () => { painting = false; };
  }

  /* =================================================================
   * 4. ĐIỀU HƯỚNG HASH & KHỞI ĐỘNG
   * ================================================================= */
  let activeTransition, navigationSerial = 0;
  window.addEventListener('hashchange', () => {
    const next = (location.hash.slice(1) || 'home').replace(/^settings$/, 'account');
    if (next.startsWith('home-')) return;
    route = next; menuOpen = false; if (modal.open) closeModal();
    const serial = ++navigationSerial;
    activeTransition?.skipTransition();
    const update = () => { if (serial !== navigationSerial) return; route = next; render(true); window.scrollTo({ top: 0, behavior: 'instant' }); };
    if (document.startViewTransition && !motionPaused && !matchMedia('(prefers-reduced-motion: reduce)').matches) {
      activeTransition = document.startViewTransition(update);
      activeTransition.ready.catch(() => {}); activeTransition.finished.catch(() => {}); activeTransition.updateCallbackDone.catch(() => {});
    } else update();
  });

  render(true);
  syncFromServer(true);
})();
