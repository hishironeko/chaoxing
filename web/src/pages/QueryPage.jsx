import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import { Search, Loader2, CheckCircle2, AlertCircle, Clock, StopCircle } from 'lucide-react';
import api from '../api/axios';
import { formatTimestamp, courseStatusInfoOf, progressWidth } from '../lib/status';

const QUERY_STATUS = {
  running: { text: '刷课进行中', color: 'text-blue-600', icon: Clock },
  completed: { text: '刷课已完成', color: 'text-green-600', icon: CheckCircle2 },
  error: { text: '任务遇到问题，处理中', color: 'text-red-600', icon: AlertCircle },
  cancelled: { text: '任务已暂停', color: 'text-orange-600', icon: StopCircle },
  interrupted: { text: '任务临时中断，处理中', color: 'text-yellow-600', icon: Clock },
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
    <div className="p-3 bg-white border border-gray-200 rounded-lg">
      <div className="flex items-center justify-between mb-2">
        <span className="font-medium text-gray-900 text-sm truncate mr-2">{course.title}</span>
        <span className={`text-xs px-2 py-0.5 rounded-full flex-shrink-0 ${info.badge}`}>{info.text}</span>
      </div>
      <div className="flex items-center space-x-3">
        <div className="flex-1 bg-gray-100 rounded-full h-2 overflow-hidden">
          <div
            className={`h-full transition-all duration-500 ${course.status === 'error' ? 'bg-red-400' : 'bg-gradient-to-r from-blue-500 to-indigo-500'}`}
            style={{ width: `${width}%` }}
          />
        </div>
        <span className="text-xs text-muted-foreground flex-shrink-0 w-24 text-right">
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
          <h1 className="text-3xl font-bold text-gray-900">刷课进度查询</h1>
          <p className="text-muted-foreground mt-2">输入你的账号手机号，查询每门课程的刷课进度</p>
        </div>

        <Card>
          <CardHeader>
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
              <Button onClick={handleQuery} disabled={loading}>
                {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : '查询'}
              </Button>
            </div>

            {error && (
              <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-600">
                {error}
              </div>
            )}

            {result && result.status === 'unknown' && (
              <div className="p-4 bg-gray-50 border border-gray-200 rounded-lg text-center text-sm text-muted-foreground">
                未找到该账号的记录，请确认手机号是否正确
              </div>
            )}

            {result && info && (
              <div className="p-5 bg-gradient-to-r from-blue-50 to-indigo-50 border border-blue-100 rounded-lg space-y-4">
                <div className="flex items-center">
                  <info.icon className={`mr-3 h-6 w-6 ${info.color}`} />
                  <div>
                    <p className={`font-bold text-lg ${info.color}`}>{info.text}</p>
                    <p className="text-xs text-muted-foreground mt-0.5">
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
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
};

export default QueryPage;
