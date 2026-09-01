export const maskPhone = (username) => {
  const value = String(username || '');
  if (/^\d{11}$/.test(value)) {
    return `${value.slice(0, 3)}****${value.slice(7)}`;
  }
  if (value.length <= 4) {
    return value.replace(/./g, '*');
  }
  return `${value.slice(0, 2)}****${value.slice(-2)}`;
};

export const STATUS_INFO = {
  idle: { text: '空闲', color: 'text-gray-500', badge: 'bg-gray-100 text-gray-600' },
  running: { text: '学习中', color: 'text-blue-600', badge: 'bg-blue-100 text-blue-700' },
  completed: { text: '已完成', color: 'text-green-600', badge: 'bg-green-100 text-green-700' },
  error: { text: '出现错误', color: 'text-red-600', badge: 'bg-red-100 text-red-700' },
  cancelled: { text: '已停止', color: 'text-orange-600', badge: 'bg-orange-100 text-orange-700' },
  interrupted: { text: '意外中断', color: 'text-yellow-600', badge: 'bg-yellow-100 text-yellow-700' },
  unknown: { text: '未知', color: 'text-gray-500', badge: 'bg-gray-100 text-gray-600' },
};

export const statusInfoOf = (status) => STATUS_INFO[status] || STATUS_INFO.unknown;

export const COURSE_STATUS_INFO = {
  pending: { text: '排队中', color: 'text-gray-500', badge: 'bg-gray-100 text-gray-600' },
  running: { text: '进行中', color: 'text-blue-600', badge: 'bg-blue-100 text-blue-700' },
  completed: { text: '已完成', color: 'text-green-600', badge: 'bg-green-100 text-green-700' },
  error: { text: '异常', color: 'text-red-600', badge: 'bg-red-100 text-red-700' },
};

export const courseStatusInfoOf = (status) => COURSE_STATUS_INFO[status] || COURSE_STATUS_INFO.pending;

export const formatTimestamp = (ts) => {
  if (!ts) return '-';
  return new Date(ts * 1000).toLocaleString('zh-CN');
};

export const errorMessageOf = (err, fallback = '请求失败') =>
  err?.response?.data?.msg || err?.message || fallback;

export const progressWidth = (completed, total) =>
  total ? Math.min(100, (completed / total) * 100) : 0;
