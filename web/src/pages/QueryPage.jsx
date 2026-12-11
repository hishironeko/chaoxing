import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import { Search, Loader2, CheckCircle2, AlertCircle, Clock, StopCircle } from 'lucide-react';
import api from '../api/axios';
import { formatTimestamp, courseStatusInfoOf, progressWidth } from '../lib/status';
import { PageFade as ResultFade } from '../components/motion/Reveal';

const QUERY_STATUS = {
  running: { text: '刷课进行中', color: 'text-[#3E5BA9]', icon: Clock },
  completed: { text: '刷课已完成', color: 'text-[#232D4D]', icon: CheckCircle2 },
  error: { text: '任务遇到问题，处理中', color: 'text-[#B3402F]', icon: AlertCircle },
  cancelled: { text: '任务已暂停', color: 'text-[#5B6472]', icon: StopCircle },
  interrupted: { text: '任务临时中断，处理中', color: 'text-[#9A6B00]', icon: Clock },
};

const CourseRow = ({ course }) => {
  const info = courseStatusInfoOf(course.status);
  const total = course.total_tasks || 0;
  const completed = course.completed_tasks || 0;
  const width = progressWidth(completed, total);
  const label = total
    ? `${completed} / ${total} 个任务点`
    : course.status === 'error'
      ? '0 / 0 个任务点'
      : '尚未开始';

  return (
    <div className="p-3 bg-card border border-border">
      <div className="flex items-center justify-between mb-2">
        <span className="font-medium text-[#232D4D] text-sm truncate mr-2">{course.title}</span>
        <span className={`text-xs px-2 py-0.5 rounded-full flex-shrink-0 ${info.badge}`}>{info.text}</span>
      </div>
      <div className="flex items-center space-x-3">
        <div className="flex-1 bg-[#E2E4EA] h-1.5 rounded-full overflow-hidden">
          <div
            className={`h-full w-full rounded-full origin-left transition-transform duration-700 ease-[cubic-bezier(0.16,1,0.3,1)] ${course.status === 'error' ? 'bg-[#B3402F]' : course.status === 'completed' ? 'bg-[#22705B]' : 'bg-[#C9970A]'}`}
            style={{ transform: `scaleX(${width / 100})` }}
          />
        </div>
        <span className="text-xs text-[#6B7280] flex-shrink-0 w-24 text-right">
          {label}
        </span>
      </div>
    </div>
  );
};

const QueryPage = () => {
  const [phone, setPhone] = useState('');
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState(null);
  const [error, setError] = useState('');

  const handleQuery = async () => {
    const value = phone.trim();
    if (!value) {
      setError('请输入报名时的手机号');
      return;
    }
    setLoading(true);
    setError('');
    setResult(null);
    try {
      const response = await api.get('/query/progress', { params: { phone: value } });
      setResult(response.data.data);
    } catch (err) {
      if (err?.response?.status === 429) {
        setError('查询太频繁了，请一分钟后再试');
      } else {
        setError(err?.response?.data?.msg || '查询失败，请稍后重试');
      }
    } finally {
      setLoading(false);
    }
  };

  const info = result ? QUERY_STATUS[result.status] : null;
  const courses = result?.courses || [];

  return (
    <div className="p-6">
      <div className="max-w-xl mx-auto">
        <div className="text-center mb-8 mt-6">
          <h1 className="text-3xl font-bold text-[#232D4D]">刷课进度查询</h1>
          <p className="text-[#6B7280] mt-2">输入你的账号手机号，查询每门课程的刷课进度</p>
        </div>

        <Card>
          <CardHeader aria-live="polite">
            <CardTitle className="flex items-center">
              <Search className="mr-2 h-5 w-5" />
              查询进度
            </CardTitle>
            <CardDescription>按课程展示已完成的任务点数，排队中的课程尚未开始计数</CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex space-x-2">
              <Input
                type="tel"
                placeholder="请输入手机号"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                onKeyDown={(e) => e.key === 'Enter' && handleQuery()}
              />
              <Button onClick={handleQuery} disabled={loading} className="whitespace-nowrap">
                {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : '查询'}
              </Button>
            </div>

            {error && (
              <div aria-live="polite" className="p-3 bg-[#F7E5E1] text-sm text-[#9C3223]">
                {error}
              </div>
            )}

            {result && result.status === 'unknown' && (
              <div className="p-4 border border-dashed border-[#C9CFDD] rounded-lg text-center text-sm text-[#6B7280]">
                未找到该账号的记录，请确认手机号是否正确
              </div>
            )}

            {result && info && (
              <ResultFade className="p-5 bg-card border border-border rounded-lg space-y-4">
                <div className="flex items-center">
                  <info.icon className={`mr-3 h-6 w-6 ${info.color}`} />
                  <div>
                    <p className={`font-bold text-lg ${info.color}`}>{info.text}</p>
                    <p className="text-xs text-[#6B7280] mt-0.5">
                      最近更新：{formatTimestamp(result.updated_at)}
                    </p>
                  </div>
                </div>

                {courses.length > 0 && (
                  <div className="space-y-2">
                    {courses.map((course, idx) => (
                      <CourseRow key={`${course.title}-${idx}`} course={course} />
                    ))}
                  </div>
                )}
              </ResultFade>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};

export default QueryPage;
