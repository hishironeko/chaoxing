import React, { useState, useEffect, useRef } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from './ui/Card';
import {
  CheckCircle2, Clock, AlertCircle, Play, BookOpen,
  FileText, XCircle, Loader2, ChevronDown, ChevronRight, Film, MonitorPlay, StopCircle, ArrowDown,
} from 'lucide-react';
import api from '../api/axios';
import { statusInfoOf, formatTimestamp, progressWidth } from '../lib/status';
import { Stagger, StaggerItem } from './motion/Reveal';
import { CountUp } from '../lib/useCountUp';

const TERMINAL_STATUSES = ['completed', 'error', 'cancelled', 'interrupted', 'idle'];

const getLogLevelColor = (text) => {
  if (text.includes('| ERROR |')) return 'text-red-400';
  if (text.includes('| WARNING |')) return 'text-amber-400';
  if (text.includes('| SUCCESS |')) return 'text-emerald-400';
  return 'text-neutral-300';
};

const getCourseStatusIcon = (status) => {
  switch (status) {
    case 'running':
      return <Loader2 className="h-4 w-4 text-[#3E5BA9] animate-spin" />;
    case 'completed':
      return <CheckCircle2 className="h-4 w-4 text-[#3E5BA9]" />;
    case 'error':
      return <XCircle className="h-4 w-4 text-[#C4675A]" />;
    default:
      return <Clock className="h-4 w-4 text-[#9AA1AD]" />;
  }
};

const StudyProgress = ({ username }) => {
  const [taskStatus, setTaskStatus] = useState(null);
  const [taskDetails, setTaskDetails] = useState(null);
  const [logs, setLogs] = useState([]);
  const [expandedCourses, setExpandedCourses] = useState(new Set());
  const logsContainerRef = useRef(null);
  const cursorRef = useRef(0);
  // 日志跟随：用户上翻历史时暂停自动滚动，回到最新才恢复
  const stickRef = useRef(true);
  const [stick, setStick] = useState(true);

  const handleLogScroll = (e) => {
    const el = e.currentTarget;
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
    stickRef.current = nearBottom;
    setStick(nearBottom);
  };

  const scrollToLatest = () => {
    stickRef.current = true;
    setStick(true);
    const container = logsContainerRef.current;
    if (container) container.scrollTo({ top: container.scrollHeight, behavior: 'smooth' });
  };

  const encoded = encodeURIComponent(username);

  useEffect(() => {
    const fetchStatus = async () => {
      try {
        const response = await api.get(`/accounts/${encoded}/status`);
        if (response.data.status) {
          setTaskStatus(response.data.data);
        }
      } catch (err) {
        console.error('获取任务状态失败:', err);
      }
    };

    const fetchDetails = async () => {
      try {
        const response = await api.get(`/accounts/${encoded}/details`);
        if (response.data.status) {
          setTaskDetails(response.data.data);
        }
      } catch (err) {
        console.error('获取任务详情失败:', err);
      }
    };

    const fetchLogs = async () => {
      try {
        const response = await api.get(`/accounts/${encoded}/logs`, {
          params: { after: cursorRef.current },
        });
        if (response.data.status) {
          const { lines, cursor } = response.data.data;
          cursorRef.current = cursor;
          if (lines.length > 0) {
            setLogs((prev) => [...prev.slice(-999), ...lines]);
          }
        }
      } catch (err) {
        console.error('获取日志失败:', err);
      }
    };

    fetchStatus();
    fetchDetails();
    fetchLogs();
    const timer = setInterval(() => {
      fetchStatus();
      fetchDetails();
      fetchLogs();
    }, 2000);
    return () => clearInterval(timer);
  }, [encoded]);

  useEffect(() => {
    if (stickRef.current) {
      const container = logsContainerRef.current;
      if (container) container.scrollTop = container.scrollHeight;
    }
  }, [logs]);

  const toggleCourse = (courseId) => {
    setExpandedCourses((prev) => {
      const newSet = new Set(prev);
      if (newSet.has(courseId)) {
        newSet.delete(courseId);
      } else {
        newSet.add(courseId);
      }
      return newSet;
    });
  };

  const statusValue = taskStatus?.status || 'idle';
  const statusInfo = statusInfoOf(statusValue);
  const StatusIcon = statusValue === 'running' ? Play
    : statusValue === 'completed' ? CheckCircle2
    : statusValue === 'error' ? AlertCircle
    : statusValue === 'cancelled' || statusValue === 'stopping' ? StopCircle
    : Clock;

  const stats = taskStatus?.stats || {};
  const percent = progressWidth(stats.completed_tasks || 0, stats.total_tasks || 0);

  // 课程进度：运行态用 progress/total；终态快照没有这两个字段，从 courses 数组推导
  const snapshotCourses = taskStatus?.courses || [];
  const courseTotal = snapshotCourses.length || taskStatus?.total || 0;
  const courseDone = snapshotCourses.length
    ? snapshotCourses.filter((c) => c.status === 'completed').length
    : taskStatus?.progress || 0;

  const formatTime = (seconds) => {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  };

  return (
    <div className="space-y-6">
      {/* 统计：内联数字组，竖 hairline 分隔 */}
      <Stagger className="flex flex-wrap items-stretch border-y border-border">
        {[
          { label: '课程进度', node: <><CountUp value={courseDone} /> / <CountUp value={courseTotal} /></> },
          { label: '章节统计', node: <><CountUp value={stats.completed_chapters || 0} /> / <CountUp value={stats.total_chapters || 0} /></> },
          {
            label: '任务状态',
            node: (
              <span className={`flex items-center gap-2 text-2xl font-bold ${statusInfo.color}`}>
                <StatusIcon className="h-6 w-6" />
                {statusInfo.text}
              </span>
            ),
          },
          { label: '任务点', node: <><CountUp value={stats.completed_tasks || 0} /> / <CountUp value={stats.total_tasks || 0} /></> },
        ].map(({ label, node }, i) => (
          <StaggerItem key={label} className={`pr-8 ${i > 0 ? 'pl-8 border-l border-[#D8DBE3]' : ''} py-4`}>
            <p className="text-xs text-[#6B7280]">{label}</p>
            <p className="text-2xl font-bold text-[#232D4D] mt-1 leading-none flex items-center min-h-[2rem]">{node}</p>
          </StaggerItem>
        ))}
      </Stagger>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Main Content Area */}
        <div className="lg:col-span-2 space-y-6">
          {/* Current Progress */}
          <Card>
            <CardHeader>
              <CardTitle>当前进度</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <div className="flex justify-between text-sm mb-2">
                  <span className="text-muted-foreground">任务点进度</span>
                  <span className="font-semibold">
                    {stats.completed_tasks || 0} / {stats.total_tasks || 0} 个任务点
                  </span>
                </div>
                <div className="w-full bg-[#E2E4EA] rounded-full h-3 overflow-hidden">
                  <div
                    className={`h-full w-full rounded-full origin-left transition-transform duration-700 ease-[cubic-bezier(0.16,1,0.3,1)] ${
                      statusValue === 'error' ? 'bg-[#B3402F]'
                      : statusValue === 'completed' ? 'bg-[#22705B]'
                      : 'bg-[#C9970A]'
                    }`}
                    style={{ transform: `scaleX(${percent / 100})` }}
                  />
                </div>
              </div>

              {statusValue === 'running' && taskStatus?.current_course && (
                <div className="p-4 bg-[#E5E9F4] rounded-lg border border-[#C9CFDD]">
                  <div className="flex items-start">
                    <div className="p-2 bg-card rounded-lg shadow-sm mr-4">
                      <Loader2 className="h-6 w-6 text-[#3E5BA9] animate-spin" />
                    </div>
                    <div className="flex-1">
                      <p className="text-sm text-[#3E5BA9] font-medium mb-1">正在学习</p>
                      <h3 className="text-lg font-bold text-[#232D4D] mb-1">{taskStatus.current_course}</h3>
                      {taskStatus.current_chapter && (
                        <div className="flex items-center text-sm text-[#6B7280]">
                          <span className="bg-[#DCE1F0] text-[#33498C] px-2 py-0.5 rounded text-xs mr-2">章节</span>
                          {taskStatus.current_chapter}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* 视频播放进度 */}
              {taskDetails?.active_jobs && Object.keys(taskDetails.active_jobs).length > 0 && (
                <div className="space-y-4 mt-6 pt-6 border-t border-border">
                  <div className="flex items-center space-x-2 mb-4">
                    <MonitorPlay className="h-5 w-5 text-[#3E5BA9]" />
                    <h3 className="font-semibold text-[#232D4D]">
                      正在播放视频 ({Object.keys(taskDetails.active_jobs).length})
                    </h3>
                  </div>
                  <div className="grid grid-cols-1 gap-4">
                    {Object.values(taskDetails.active_jobs).map((job, index) => (
                      <div key={index} className="bg-card border border-border rounded-xl p-4 shadow-sm">
                        <div className="flex justify-between items-start mb-3">
                          <div className="flex items-start space-x-3 overflow-hidden">
                            <div className="p-2 bg-[#E5E9F4] rounded-lg flex-shrink-0">
                              <Film className="h-5 w-5 text-[#3E5BA9]" />
                            </div>
                            <div className="min-w-0 flex-1">
                              <h4 className="font-medium text-[#232D4D] truncate" title={job.job_name}>
                                {job.job_name || '未知任务'}
                              </h4>
                              <p className="text-xs text-[#6B7280] truncate mt-0.5 flex items-center" title={job.course_name}>
                                <BookOpen className="h-3 w-3 mr-1" />
                                {job.course_name}
                              </p>
                            </div>
                          </div>
                          <span className="text-lg font-bold text-[#3E5BA9] flex-shrink-0 ml-4">
                            {Math.round(job.progress)}%
                          </span>
                        </div>
                        <div className="relative pt-1">
                          <div className="flex items-center justify-between text-xs text-[#6B7280] mb-1 font-mono">
                            <span>{formatTime(job.current_time)}</span>
                            <span>{formatTime(job.duration)}</span>
                          </div>
                          <div className="overflow-hidden h-2 flex rounded-full bg-[#E2E4EA]">
                            <div
                              style={{ transform: `scaleX(${Math.min(job.progress, 100) / 100})` }}
                              className="bg-[#3E5BA9] w-full origin-left rounded-full transition-transform duration-700 ease-[cubic-bezier(0.16,1,0.3,1)]"
                            />
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {taskStatus?.error && (
                <div className="p-4 bg-[#F7E5E1] rounded-lg">
                  <div className="flex items-start">
                    <AlertCircle className="h-5 w-5 text-[#B3402F] mr-3 mt-0.5 flex-shrink-0" />
                    <div>
                      <p className="text-sm text-[#B3402F] font-semibold mb-1">错误信息</p>
                      <p className="text-sm text-[#9C3223]">{taskStatus.error}</p>
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Course Details */}
          {taskDetails?.courses?.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center">
                  <BookOpen className="mr-2 h-5 w-5" />
                  课程明细
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="space-y-2">
                  {taskDetails.courses.map((course) => (
                    <div key={course.id} className="border border-border rounded-lg overflow-hidden">
                      <div
                        className="p-3 bg-[#F7F8FA] cursor-pointer hover:bg-[#ECEEF2] transition-colors flex items-center justify-between"
                        onClick={() => toggleCourse(course.id)}
                      >
                        <div className="flex items-center flex-1">
                          {getCourseStatusIcon(course.status)}
                          <span className="ml-3 font-medium text-[#232D4D]">{course.title}</span>
                        </div>
                        <div className="flex items-center space-x-2">
                          {course.chapters && course.chapters.length > 0 && (
                            <span className="text-xs bg-[#DCE1F0] text-[#33498C] px-2 py-1 rounded">
                              {course.chapters.filter((c) => c.has_finished).reduce((sum, c) => sum + (c.jobCount || 1), 0)}
                              {' / '}
                              {course.chapters.reduce((sum, c) => sum + (c.jobCount || 1), 0)} 任务点
                            </span>
                          )}
                          {expandedCourses.has(course.id) ? (
                            <ChevronDown className="h-4 w-4 text-[#6B7280]" />
                          ) : (
                            <ChevronRight className="h-4 w-4 text-[#6B7280]" />
                          )}
                        </div>
                      </div>

                      {expandedCourses.has(course.id) && course.chapters?.length > 0 && (
                        <div className="p-3 bg-card border-t border-border">
                          <div className="space-y-1">
                            {course.chapters.map((chapter, idx) => (
                              <div key={chapter.id} className="flex items-center text-sm py-2 px-3 hover:bg-[#F7F8FA] rounded">
                                <span className="text-[#9AA1AD] mr-3 w-6">{idx + 1}.</span>
                                <span className="flex-1 text-[#3E4557]">{chapter.title}</span>
                                {chapter.has_finished && (
                                  <CheckCircle2 className="h-4 w-4 text-[#3E5BA9] ml-2" />
                                )}
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )}

          {/* Execution Logs */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center">
                <FileText className="mr-2 h-5 w-5" />
                执行日志
              </CardTitle>
            </CardHeader>
            <CardContent>
              <div
                ref={logsContainerRef}
                className="bg-neutral-950 rounded-md p-4 h-[400px] overflow-y-auto font-mono text-xs"
                onScroll={handleLogScroll}
              >
                {logs.length === 0 ? (
                  <p className="text-neutral-400">等待日志输出...</p>
                ) : (
                  logs.map((line) => (
                    <div key={line.seq} className={`mb-1 whitespace-pre-wrap break-all ${getLogLevelColor(line.text)}`}>
                      {line.text}
                    </div>
                  ))
                )}
              </div>
              <div className="mt-2 h-6 text-right" aria-live="polite">
                <button
                  type="button"
                  onClick={scrollToLatest}
                  aria-hidden={stick}
                  tabIndex={stick ? -1 : 0}
                  className={`inline-flex items-center text-xs text-primary hover:text-primary/80 font-medium ${stick ? 'invisible pointer-events-none' : ''}`}
                >
                  回到最新
                  <ArrowDown className="ml-1 h-3 w-3" />
                </button>
              </div>
            </CardContent>
          </Card>
        </div>

        {/* Sidebar */}
        <div className="lg:col-span-1 space-y-6">
          <Card>
            <CardHeader>
              <CardTitle>任务信息</CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <div>
                <p className="text-sm text-muted-foreground">开始时间</p>
                <p className="text-sm font-semibold mt-1">{formatTimestamp(taskStatus?.start_time)}</p>
              </div>
              <div>
                <p className="text-sm text-muted-foreground">结束时间</p>
                <p className="text-sm font-semibold mt-1">
                  {TERMINAL_STATUSES.includes(statusValue)
                    ? formatTimestamp(taskStatus?.finished_at)
                    : '-'}
                </p>
              </div>

              {statusValue === 'completed' && (
                <div className="p-3 bg-[#E5E9F4] border border-[#C9CFDD] rounded-lg">
                  <p className="text-sm font-semibold text-[#33498C] flex items-center">
                    <CheckCircle2 className="mr-2 h-4 w-4" />
                    所有任务已完成！
                  </p>
                </div>
              )}
              {statusValue === 'error' && (
                <div className="p-3 bg-[#F7E5E1] rounded-lg">
                  <p className="text-sm font-semibold text-[#9C3223] flex items-center">
                    <AlertCircle className="mr-2 h-4 w-4" />
                    任务执行失败
                  </p>
                </div>
              )}
              {statusValue === 'cancelled' && (
                <div className="p-3 bg-[#EDEEF2] border border-[#D8DBE3] rounded-lg">
                  <p className="text-sm font-semibold text-[#9A6B00] flex items-center">
                    <StopCircle className="mr-2 h-4 w-4" />
                    任务已手动停止
                  </p>
                </div>
              )}
            </CardContent>
          </Card>

          {stats && Object.keys(stats).length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle>详细统计</CardTitle>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">总章节数</span>
                  <span className="font-semibold text-[#232D4D]">{stats.total_chapters || 0}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">已完成章节</span>
                  <span className="font-semibold text-[#33498C]">{stats.completed_chapters || 0}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">总任务数</span>
                  <span className="font-semibold text-[#232D4D]">{stats.total_tasks || 0}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">已完成任务</span>
                  <span className="font-semibold text-[#33498C]">{stats.completed_tasks || 0}</span>
                </div>
                {stats.failed_tasks > 0 && (
                  <div className="flex justify-between items-center">
                    <span className="text-sm text-muted-foreground">失败任务</span>
                    <span className="font-semibold text-[#B3402F]">{stats.failed_tasks}</span>
                  </div>
                )}
                {stats.skipped_tasks > 0 && (
                  <div className="flex justify-between items-center">
                    <span className="text-sm text-muted-foreground">跳过任务</span>
                    <span className="font-semibold text-[#9A6B00]">{stats.skipped_tasks}</span>
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      </div>
    </div>
  );
};

export default StudyProgress;
