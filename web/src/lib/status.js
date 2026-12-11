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

// 主题：藏青 #232D4D / 靛蓝 #3E5BA9；状态语义：绿=完成 · 黄=进行中 · 红=错误
export const STATUS_INFO = {
  idle: { text: '空闲', color: 'text-[#6B7280]', badge: 'bg-transparent text-[#6B7280] border border-[#D8DBE3]' },
  running: { text: '学习中', color: 'text-[#3E5BA9]', badge: 'bg-[#E5E9F4] text-[#33498C]' },
  stopping: { text: '停止中', color: 'text-[#5B6472]', badge: 'bg-[#EDEEF2] text-[#5B6472]' },
  completed: { text: '已完成', color: 'text-[#1F7A4D]', badge: 'bg-[#DFF2E7] text-[#1B6B43]' },
  error: { text: '出现错误', color: 'text-[#B3402F]', badge: 'bg-[#F7E5E1] text-[#9C3223]' },
  cancelled: { text: '已停止', color: 'text-[#5B6472]', badge: 'bg-[#EDEEF2] text-[#5B6472]' },
  interrupted: { text: '意外中断', color: 'text-[#9A6B00]', badge: 'bg-[#F5EDD8] text-[#8A6200]' },
  unknown: { text: '未知', color: 'text-[#6B7280]', badge: 'bg-transparent text-[#6B7280] border border-[#D8DBE3]' },
};

export const statusInfoOf = (status) => STATUS_INFO[status] || STATUS_INFO.unknown;

export const COURSE_STATUS_INFO = {
  pending: { text: '排队中', color: 'text-[#9A6B00]', badge: 'bg-[#F5EDD8] text-[#8A6200]' },
  running: { text: '进行中', color: 'text-[#9A6B00]', badge: 'bg-[#F5EDD8] text-[#8A6200]' },
  partial: { text: '部分完成', color: 'text-[#9A6B00]', badge: 'bg-[#F5EDD8] text-[#8A6200]' },
  completed: { text: '已完成', color: 'text-[#1F7A4D]', badge: 'bg-[#DFF2E7] text-[#1B6B43]' },
  error: { text: '异常', color: 'text-[#B3402F]', badge: 'bg-[#F7E5E1] text-[#9C3223]' },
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
