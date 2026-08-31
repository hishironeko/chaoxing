import React, { useState, useEffect, useCallback } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import Label from '../components/ui/Label';
import AdvancedSettings from '../components/AdvancedSettings';
import StudyProgress from '../components/StudyProgress';
import {
  ArrowLeft, Play, Square, BookOpen, Settings, Loader2, RefreshCw, Save,
} from 'lucide-react';
import api from '../api/axios';
import { maskPhone, statusInfoOf, errorMessageOf } from '../lib/status';

const DEFAULT_OVERRIDE = {
  speed: 1.0,
  jobs: 4,
  notopen_action: 'retry',
  tiku_config: {},
  notification_config: {},
  ocr_config: {},
};

const AccountDetailPage = ({ username }) => {
  const encoded = encodeURIComponent(username);

  const [account, setAccount] = useState(null);
  const [status, setStatus] = useState({ status: 'idle' });

  const [courses, setCourses] = useState([]);
  const [coursesLoading, setCoursesLoading] = useState(false);
  const [coursesError, setCoursesError] = useState('');
  const [selectedCourses, setSelectedCourses] = useState([]);
  const [savingCourses, setSavingCourses] = useState(false);

  const [overrideEnabled, setOverrideEnabled] = useState(false);
  const [override, setOverride] = useState(DEFAULT_OVERRIDE);
  const [savingOverride, setSavingOverride] = useState(false);

  const [notice, setNotice] = useState('');
  const [actionBusy, setActionBusy] = useState(false);

  const fetchAccount = useCallback(async () => {
    try {
      const response = await api.get('/accounts');
      if (response.data.status) {
        const record = (response.data.data || []).find((a) => a.username === username);
        if (record) {
          setAccount(record);
          setStatus(record.status || { status: 'idle' });
          setSelectedCourses(record.selected_courses || []);
          const hasOverride = record.override != null;
          setOverrideEnabled(hasOverride);
          if (hasOverride) {
            setOverride({ ...DEFAULT_OVERRIDE, ...record.override });
          }
        }
      }
    } catch (err) {
      console.error('获取账号信息失败:', err);
    }
  }, [username]);

  const fetchStatus = useCallback(async () => {
    try {
      const response = await api.get(`/accounts/${encoded}/status`);
      if (response.data.status) {
        setStatus(response.data.data);
      }
    } catch (err) {
      console.error('获取任务状态失败:', err);
    }
  }, [encoded]);

  const fetchCourses = useCallback(async () => {
    setCoursesLoading(true);
    setCoursesError('');
    try {
      const response = await api.get(`/accounts/${encoded}/courses`);
      if (response.data.status) {
        setCourses(response.data.data || []);
      }
    } catch (err) {
      setCoursesError(errorMessageOf(err, '获取课程列表失败'));
    } finally {
      setCoursesLoading(false);
    }
  }, [encoded]);

  useEffect(() => {
    fetchAccount();
    fetchStatus();
    const timer = setInterval(fetchStatus, 3000);
    return () => clearInterval(timer);
  }, [fetchAccount, fetchStatus]);

  const toggleCourse = (courseId) => {
    setSelectedCourses((prev) =>
      prev.includes(courseId) ? prev.filter((id) => id !== courseId) : [...prev, courseId]
    );
  };

  const handleSaveCourses = async () => {
    setSavingCourses(true);
    setNotice('');
    try {
      const response = await api.put(`/accounts/${encoded}`, { selected_courses: selectedCourses });
      setNotice(response.data.status ? '选课已保存' : response.data.msg || '保存失败');
    } catch (err) {
      setNotice(errorMessageOf(err, '保存失败'));
    } finally {
      setSavingCourses(false);
    }
  };

  const handleSaveOverride = async () => {
    setSavingOverride(true);
    setNotice('');
    try {
      const response = await api.put(`/accounts/${encoded}`, {
        override: overrideEnabled ? override : null,
      });
      setNotice(response.data.status ? '账号配置已保存' : response.data.msg || '保存失败');
    } catch (err) {
      setNotice(errorMessageOf(err, '保存失败'));
    } finally {
      setSavingOverride(false);
    }
  };

  const handleStart = async () => {
    setActionBusy(true);
    setNotice('');
    try {
      await api.post(`/accounts/${encoded}/start`);
      setNotice('任务已启动');
      fetchStatus();
    } catch (err) {
      setNotice(errorMessageOf(err, '启动失败'));
    } finally {
      setActionBusy(false);
    }
  };

  const handleStop = async () => {
    setActionBusy(true);
    setNotice('');
    try {
      await api.post(`/accounts/${encoded}/stop`);
      setNotice('已发送停止指令，任务会在最近的检查点停下');
      fetchStatus();
    } catch (err) {
      setNotice(errorMessageOf(err, '停止失败'));
    } finally {
      setActionBusy(false);
    }
  };

  const running = status.status === 'running';
  const info = statusInfoOf(status.status);

  return (
    <div className="p-6">
      <div className="max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6">
          <div className="flex items-center">
            <a
              href="#/"
              className="mr-4 p-2 rounded-md hover:bg-gray-100 text-gray-600 transition-colors"
              title="返回账号列表"
            >
              <ArrowLeft className="h-5 w-5" />
            </a>
            <div>
              <h1 className="text-3xl font-bold text-gray-900 flex items-center">
                {maskPhone(username)}
                <span className={`ml-3 text-sm font-medium px-2.5 py-1 rounded-full ${info.badge}`}>
                  {info.text}
                </span>
              </h1>
              <p className="text-muted-foreground mt-1">
                {account?.note || '无备注'}
                {running && status.current_course ? ` · 正在学习 ${status.current_course}` : ''}
              </p>
            </div>
          </div>
          {running ? (
            <Button variant="outline" className="text-red-600" onClick={handleStop} disabled={actionBusy}>
              <Square className="mr-2 h-4 w-4" />
              停止任务
            </Button>
          ) : (
            <Button onClick={handleStart} disabled={actionBusy}>
              {actionBusy ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <Play className="mr-2 h-4 w-4" />}
              开始任务
            </Button>
          )}
        </div>

        {notice && (
          <div className="mb-4 p-3 bg-blue-50 border border-blue-200 rounded-lg text-sm text-blue-700">
            {notice}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-6">
          {/* 选课 */}
          <Card className="lg:col-span-2">
            <CardHeader>
              <div className="flex items-center justify-between">
                <div>
                  <CardTitle className="flex items-center">
                    <BookOpen className="mr-2 h-5 w-5" />
                    课程选择
                  </CardTitle>
                  <CardDescription>不选择任何课程则学习全部课程</CardDescription>
                </div>
                <Button variant="outline" size="sm" onClick={fetchCourses} disabled={coursesLoading || running}>
                  <RefreshCw className={`mr-2 h-4 w-4 ${coursesLoading ? 'animate-spin' : ''}`} />
                  刷新课程
                </Button>
              </div>
            </CardHeader>
            <CardContent>
              {running && (
                <div className="mb-3 p-2 bg-orange-50 border border-orange-200 rounded text-xs text-orange-600">
                  任务运行中无法刷新课程（避免重复登录顶号），请先停止任务
                </div>
              )}
              {coursesLoading ? (
                <div className="flex items-center justify-center py-10 text-muted-foreground">
                  <Loader2 className="mr-2 h-5 w-5 animate-spin" />
                  正在登录超星获取课程列表...
                </div>
              ) : coursesError ? (
                <div className="p-3 bg-red-50 border border-red-200 rounded-lg text-sm text-red-600">
                  {coursesError}
                </div>
              ) : courses.length === 0 ? (
                <p className="text-muted-foreground text-center py-10">
                  点击右上角「刷新课程」加载该账号的课程列表
                </p>
              ) : (
                <div className="space-y-3 max-h-[360px] overflow-y-auto">
                  {courses.map((course) => (
                    <div
                      key={course.courseId}
                      className={`p-4 rounded-lg border-2 cursor-pointer transition-all ${
                        selectedCourses.includes(course.courseId)
                          ? 'border-primary bg-primary/5'
                          : 'border-gray-200 hover:border-gray-300'
                      }`}
                      onClick={() => toggleCourse(course.courseId)}
                    >
                      <div className="flex items-start justify-between">
                        <div className="flex-1">
                          <h3 className="font-semibold text-gray-900">{course.title}</h3>
                          <p className="text-sm text-muted-foreground mt-1">课程ID: {course.courseId}</p>
                        </div>
                        <div
                          className={`w-5 h-5 rounded-full border-2 flex items-center justify-center ${
                            selectedCourses.includes(course.courseId)
                              ? 'border-primary bg-primary'
                              : 'border-gray-300'
                          }`}
                        >
                          {selectedCourses.includes(course.courseId) && (
                            <div className="w-2 h-2 bg-white rounded-full" />
                          )}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
            <CardFooter>
              <Button onClick={handleSaveCourses} disabled={savingCourses || coursesLoading}>
                <Save className="mr-2 h-4 w-4" />
                {savingCourses ? '保存中...' : '保存选课'}
              </Button>
            </CardFooter>
          </Card>

          {/* 独立配置 */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center">
                <Settings className="mr-2 h-5 w-5" />
                独立配置
              </CardTitle>
              <CardDescription>开启后覆盖全局设置，仅对该账号生效</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <label className="flex items-center space-x-2 cursor-pointer">
                <input
                  type="checkbox"
                  className="h-4 w-4 rounded border-gray-300 text-primary focus:ring-primary"
                  checked={overrideEnabled}
                  onChange={(e) => setOverrideEnabled(e.target.checked)}
                />
                <span className="text-sm font-medium">启用该账号的独立配置</span>
              </label>

              {overrideEnabled && (
                <>
                  <div className="space-y-2">
                    <Label htmlFor="ov-speed">播放倍速</Label>
                    <Input
                      id="ov-speed"
                      type="number"
                      min="1"
                      max="2"
                      step="0.1"
                      value={override.speed}
                      onChange={(e) => setOverride({ ...override, speed: parseFloat(e.target.value) || 1.0 })}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="ov-jobs">并发章节数</Label>
                    <Input
                      id="ov-jobs"
                      type="number"
                      min="1"
                      max="10"
                      value={override.jobs}
                      onChange={(e) => setOverride({ ...override, jobs: parseInt(e.target.value, 10) || 1 })}
                    />
                  </div>
                  <div className="space-y-2">
                    <Label htmlFor="ov-notopen">未开放章节处理</Label>
                    <select
                      id="ov-notopen"
                      className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      value={override.notopen_action}
                      onChange={(e) => setOverride({ ...override, notopen_action: e.target.value })}
                    >
                      <option value="retry">重试</option>
                      <option value="ask">询问</option>
                      <option value="continue">跳过</option>
                    </select>
                  </div>
                  <div className="pt-2 border-t">
                    <AdvancedSettings settings={override} onChange={setOverride} />
                  </div>
                </>
              )}
            </CardContent>
            <CardFooter>
              <Button className="w-full" onClick={handleSaveOverride} disabled={savingOverride}>
                <Save className="mr-2 h-4 w-4" />
                {savingOverride ? '保存中...' : '保存账号配置'}
              </Button>
            </CardFooter>
          </Card>
        </div>

        {/* 进度监控 */}
        <h2 className="text-xl font-bold text-gray-900 mb-4">进度监控</h2>
        <StudyProgress username={username} />
      </div>
    </div>
  );
};

export default AccountDetailPage;
