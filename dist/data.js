/* DỮ LIỆU GIẢ: file này không kết nối server, không đọc dữ liệu máy tính. */
window.BeDuyData = {
  version: 1,
  selected: 'an',
  children: [
    { id: 'an', name: 'An', age: 9, emoji: '🧒', color: 'blue', quota: 90, weekend: 120, used: 45, locked: false, devices: [{ id: 'pc-an', name: 'PC của An', online: true, version: 3, applied: 3, deleted: false }], schedule: null, erased: false },
    { id: 'minh', name: 'Minh', age: 7, emoji: '👧', color: 'peach', quota: 60, weekend: 90, used: 25, locked: false, devices: [{ id: 'laptop-minh', name: 'Laptop của Minh', online: false, version: 2, applied: 2, deleted: false }], schedule: null, erased: false }
  ],
  requests: [{ id: 'r1', child: 'an', minutes: 15, reason: 'Con muốn làm xong bài vẽ tặng mẹ.', status: 'pending', time: '16:20' }],
  apps: [
    { name: 'Paint', process: 'mspaint.exe', group: 'Học tập', allowed: true, hash: 'a61f9c32' },
    { name: 'Microsoft Word', process: 'WINWORD.EXE', group: 'Học tập', allowed: true, hash: 'd87f4bc1' },
    { name: 'Trình duyệt', process: 'chrome.exe', group: 'Trình duyệt', allowed: true, hash: 'e95a82fd' },
    { name: 'Game xếp hình', process: 'puzzle.exe', group: 'Trò chơi', allowed: true, hash: 'c18b76a4' },
    { name: 'Ứng dụng chưa rõ', process: 'unknown.exe', group: 'Chưa phân loại', allowed: false, hash: 'f48c29d0' }
  ],
  domains: [
    { domain: 'example.edu', group: 'Giáo dục', allowed: true },
    { domain: 'stories.example.org', group: 'Giải trí', allowed: true },
    { domain: 'social.example.com', group: 'Mạng xã hội', allowed: false },
    { domain: 'games.example.net', group: 'Trò chơi', allowed: false },
    { domain: 'blocked.example.com', group: 'Không phù hợp lứa tuổi', allowed: false },
    { domain: 'unknown.example.org', group: 'Chưa phân loại', allowed: false }
  ],
  groups: ['Giáo dục', 'Giải trí', 'Mạng xã hội', 'Trò chơi', 'Không phù hợp lứa tuổi', 'Chưa phân loại'],
  safeSearch: true,
  audit: [{ id: 'a1', child: 'an', actor: 'Mẹ của An', at: '02/11/2026, 15:30', action: 'Đổi hạn mức ngày thường', before: '60 phút', after: '90 phút', ip: '192.0.2.10' }],
  events: [{ ts: '2026-11-02T09:20:00Z', device_id: 'pc-an', child_id: 'an', type: 'app_start', subject: 'mspaint.exe', duration_sec: 1200, policy_id: 'p3' }],
  blocked: { an: 3, minh: 1 },
  profiles: { parent: 'Mẹ của An và Minh', role: 'parent', totp: false },
  auth: { attempts: 0, lockedUntil: 0, session: false },
  scenario: 'normal'
};
