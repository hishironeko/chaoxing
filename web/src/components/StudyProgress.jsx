import React, { useState, useEffect, useRef } from 'react';
import { Card, CardHeader, CardTitle, CardContent } from './ui/Card';
import {
  CheckCircle2, Clock, AlertCircle, Play, BookOpen,
  FileText, XCircle, Loader2, ChevronDown, ChevronRight,
  Activity, TrendingUp, Film, MonitorPlay, StopCircle,
} from 'lucide-react';
import api from '../api/axios';
import { statusInfoOf, formatTimestamp } from '../lib/status';

const TERMINAL_STATUSES = ['completed', 'error', 'cancelled', 'interrupted', 'idle'];

const getLogLevelColor = (text) => {
  if (text.includes('| ERROR |')) return 'text-red-400';
  if (text.includes('| WARNING |')) return 'text-yellow-400';
  if (text.includes('| SUCCESS |')) return 'text-green-400';
  return 'text-gray-300';
};

const getCourseStatusIcon = (status) => {
  switch (status) {
    case 'running':
      return <Loader2 className="h-4 w-4 text-blue-500 animate-spin" />;
    case 'completed':
      return <CheckCircle2 className="h-4 w-4 text-green-500" />;
    case 'error':
      return <XCircle className="h-4 w-4 text-red-500" />;
    default:
      return <Clock className="h-4 w-4 text-gray-400" />;
  }
};

const StudyProgress = ({ username }) => {
  const [taskStatus, setTaskStatus] = useState(null);
  const [taskDetails, setTaskDetails] = useState(null);
  const [logs, setLogs] = useState([]);
  const [expandedCourses, setExpandedCourses] = useState(new Set());
  const logsEndRef = useRef(null);
  const cursorRef = useRef(0);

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
    logsEndRef.current?.scrollIntoView({ behavior: 'smooth' });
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
    : statusValue === 'cancelled' ? StopCircle
    : Clock;

  const stats = taskStatus?.stats || {};
  const percent = stats.total_tasks
    ? Math.min(100, Math.round((stats.completed_tasks / stats.total_tasks) * 100))
    : 0;

  const formatTime = (seconds) => {
    const m = Math.floor(seconds / 60);
    const s = Math.floor(seconds % 60);
    return `${m.toString().padStart(2, '0')}:${s.toString().padStart(2, '0')}`;
  };

  return (
    <div className="space-y-6">
      {/* Statistics Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-muted-foreground">课程进度</p>
                <p className="text-2xl font-bold text-gray-900 mt-1">
                  {taskStatus?.progress || 0} / {taskStatus?.total || 0}
                </p>
              </div>
              <BookOpen className="h-8 w-8 text-blue-500" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-muted-foreground">章节统计</p>
                <p className="text-2xl font-bold text-gray-900 mt-1">
                  {stats.completed_chapters || 0} / {stats.total_chapters || 0}
                </p>
              </div>
              <FileText className="h-8 w-8 text-green-500" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-muted-foreground">任务状态</p>
                <p className="text-lg font-semibold mt-1 flex items-center">
                  <StatusIcon className={`mr-2 h-5 w-5 ${statusInfo.color}`} />
                  {statusInfo.text}
                </p>
              </div>
              <Activity className="h-8 w-8 text-purple-500" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="pt-6">
            <div className="flex items-center justify-between">
              <div>
                <p className="text-sm font-medium text-muted-foreground">任务点</p>
                <p className="text-2xl font-bold text-gray-900 mt-1">
                  {stats.completed_tasks || 0} / {stats.total_tasks || 0}
                </p>
              </div>
              <TrendingUp className="h-8 w-8 text-orange-500" />
            </div>
          </CardContent>
        </Card>
      </div>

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
                <div className="w-full bg-gray-200 rounded-full h-3 overflow-hidden">
                  <div
                    className="bg-gradient-to-r from-blue-500 to-blue-600 h-full transition-all duration-500 ease-out"
                    style={{ width: `${percent}%` }}
                  />
                </div>
              </div>

              {statusValue === 'running' && taskStatus?.current_course && (
                <div className="p-4 bg-gradient-to-r from-blue-50 to-indigo-50 rounded-lg border border-blue-100">
                  <div className="flex items-start">
                    <div className="p-2 bg-white rounded-lg shadow-sm mr-4">
                      <Loader2 className="h-6 w-6 text-blue-600 animate-spin" />
                    </div>
                    <div className="flex-1">
                      <p className="text-sm text-blue-600 font-medium mb-1">正在学习</p>
                      <h3 className="text-lg font-bold text-gray-900 mb-1">{taskStatus.current_course}</h3>
                      {taskStatus.current_chapter && (
                        <div className="flex items-center text-sm text-gray-600">
                          <span className="bg-blue-100 text-blue-700 px-2 py-0.5 rounded text-xs mr-2">章节</span>
                          {taskStatus.current_chapter}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              )}

              {/* 视频播放进度 */}
              {taskDetails?.active_jobs && Object.keys(taskDetails.active_jobs).length > 0 && (
                <div className="space-y-4 mt-6 pt-6 border-t border-gray-100">
                  <div className="flex items-center space-x-2 mb-4">
                    <MonitorPlay className="h-5 w-5 text-indigo-600" />
                    <h3 className="font-semibold text-gray-900">
                      正在播放视频 ({Object.keys(taskDetails.active_jobs).length})
                    </h3>
                  </div>
                  <div className="grid grid-cols-1 gap-4">
                    {Object.values(taskDetails.active_jobs).map((job, index) => (
                      <div key={index} className="bg-white border border-gray-200 rounded-xl p-4 shadow-sm">
                        <div className="flex justify-between items-start mb-3">
                          <div className="flex items-start space-x-3 overflow-hidden">
                            <div className="p-2 bg-indigo-50 rounded-lg flex-shrink-0">
                              <Film className="h-5 w-5 text-indigo-500" />
                            </div>
                            <div className="min-w-0 flex-1">
                              <h4 className="font-medium text-gray-900 truncate" title={job.job_name}>
                                {job.job_name || '未知任务'}
                              </h4>
                              <p className="text-xs text-gray-500 truncate mt-0.5 flex items-center" title={job.course_name}>
                                <BookOpen className="h-3 w-3 mr-1" />
                                {job.course_name}
                              </p>
                            </div>
                          </div>
                          <span className="text-lg font-bold text-indigo-600 flex-shrink-0 ml-4">
                            {Math.round(job.progress)}%
                          </span>
                        </div>
                        <div className="relative pt-1">
                          <div className="flex items-center justify-between text-xs text-gray-500 mb-1 font-mono">
                            <span>{formatTime(job.current_time)}</span>
                            <span>{formatTime(job.duration)}</span>
                          </div>
                          <div className="overflow-hidden h-2 flex rounded-full bg-gray-100">
                            <div
                              style={{ width: `${Math.min(job.progress, 100)}%` }}
                              className="bg-indigo-500 transition-all duration-500 ease-out"
                            />
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {taskStatus?.error && (
                <div className="p-4 bg-red-50 border border-red-200 rounded-lg">
                  <div className="flex items-start">
                    <AlertCircle className="h-5 w-5 text-red-600 mr-3 mt-0.5 flex-shrink-0" />
                    <div>
                      <p className="text-sm text-red-600 font-semibold mb-1">错误信息</p>
                      <p className="text-sm text-red-700">{taskStatus.error}</p>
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
                    <div key={course.id} className="border border-gray-200 rounded-lg overflow-hidden">
                      <div
                        className="p-3 bg-gray-50 cursor-pointer hover:bg-gray-100 transition-colors flex items-center justify-between"
                        onClick={() => toggleCourse(course.id)}
                      >
                        <div className="flex items-center flex-1">
                          {getCourseStatusIcon(course.status)}
                          <span className="ml-3 font-medium text-gray-900">{course.title}</span>
                        </div>
                        <div className="flex items-center space-x-2">
                          {course.chapters && course.chapters.length > 0 && (
                            <span className="text-xs bg-blue-100 text-blue-700 px-2 py-1 rounded">
                              {course.chapters.filter((c) => c.has_finished).reduce((sum, c) => sum + (c.jobCount || 1), 0)}
                              {' / '}
                              {course.chapters.reduce((sum, c) => sum + (c.jobCount || 1), 0)} 任务点
                            </span>
                          )}
                          {expandedCourses.has(course.id) ? (
                            <ChevronDown className="h-4 w-4 text-gray-500" />
                          ) : (
                            <ChevronRight className="h-4 w-4 text-gray-500" />
                          )}
                        </div>
                      </div>

                      {expandedCourses.has(course.id) && course.chapters?.length > 0 && (
                        <div className="p-3 bg-white border-t border-gray-200">
                          <div className="space-y-1">
                            {course.chapters.map((chapter, idx) => (
                              <div key={chapter.id} className="flex items-center text-sm py-2 px-3 hover:bg-gray-50 rounded">
                                <span className="text-gray-400 mr-3 w-6">{idx + 1}.</span>
                                <span className="flex-1 text-gray-700">{chapter.title}</span>
                                {chapter.has_finished && (
                                  <CheckCircle2 className="h-4 w-4 text-green-500 ml-2" />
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
              <div className="bg-gray-900 rounded-lg p-4 h-[400px] overflow-y-auto font-mono text-xs">
                {logs.length === 0 ? (
                  <p className="text-gray-400">等待日志输出...</p>
                ) : (
                  logs.map((line) => (
                    <div key={line.seq} className={`mb-1 whitespace-pre-wrap break-all ${getLogLevelColor(line.text)}`}>
                      {line.text}
                    </div>
                  ))
                )}
                <div ref={logsEndRef} />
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
                <div className="p-3 bg-green-50 border border-green-200 rounded-lg">
                  <p className="text-sm font-semibold text-green-700 flex items-center">
                    <CheckCircle2 className="mr-2 h-4 w-4" />
                    所有任务已完成！
                  </p>
                </div>
              )}
              {statusValue === 'error' && (
                <div className="p-3 bg-red-50 border border-red-200 rounded-lg">
                  <p className="text-sm font-semibold text-red-700 flex items-center">
                    <AlertCircle className="mr-2 h-4 w-4" />
                    任务执行失败
                  </p>
                </div>
              )}
              {statusValue === 'cancelled' && (
                <div className="p-3 bg-orange-50 border border-orange-200 rounded-lg">
                  <p className="text-sm font-semibold text-orange-700 flex items-center">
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
                  <span className="font-semibold text-gray-900">{stats.total_chapters || 0}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">已完成章节</span>
                  <span className="font-semibold text-green-600">{stats.completed_chapters || 0}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">总任务数</span>
                  <span className="font-semibold text-gray-900">{stats.total_tasks || 0}</span>
                </div>
                <div className="flex justify-between items-center">
                  <span className="text-sm text-muted-foreground">已完成任务</span>
                  <span className="font-semibold text-green-600">{stats.completed_tasks || 0}</span>
                </div>
                {stats.failed_tasks > 0 && (
                  <div className="flex justify-between items-center">
                    <span className="text-sm text-muted-foreground">失败任务</span>
                    <span className="font-semibold text-red-600">{stats.failed_tasks}</span>
                  </div>
                )}
                {stats.skipped_tasks > 0 && (
                  <div className="flex justify-between items-center">
                    <span className="text-sm text-muted-foreground">跳过任务</span>
                    <span className="font-semibold text-yellow-600">{stats.skipped_tasks}</span>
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
