import React, { useState, useEffect, useRef } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import Label from '../components/ui/Label';
import AdvancedSettings from '../components/AdvancedSettings';
import {
  UserPlus, Play, Square, Trash2, Loader2, Users, Settings,
  PlayCircle, StopCircle, ChevronRight, Save,
} from 'lucide-react';
import api from '../api/axios';
import { maskPhone, statusInfoOf, errorMessageOf } from '../lib/status';

const DEFAULT_SETTINGS = {
  speed: 1.0,
  jobs: 4,
  notopen_action: 'retry',
  tiku_config: {},
  notification_config: {},
  ocr_config: {},
};

const taskPointsOf = (status) => {
  const stats = status?.stats;
  return {
    completed: stats?.completed_tasks || 0,
    total: stats?.total_tasks || 0,
  };
};

const AccountCard = ({ account, onStart, onStop, onDelete, busy }) => {
  const status = account.status || { status: 'idle' };
  const info = statusInfoOf(status.status);
  const { completed, total } = taskPointsOf(status);
  const width = total ? Math.min(100, (completed / total) * 100) : 0;
  const running = status.status === 'running';

  return (
    <Card className="hover:shadow-md transition-shadow">
      <CardContent className="pt-6">
        <div className="flex items-start justify-between mb-3">
          <a href={`#/account/${encodeURIComponent(account.username)}`} className="group min-w-0">
            <div className="flex items-center">
              <h3 className="font-bold text-gray-900 text-lg group-hover:text-primary transition-colors">
                {maskPhone(account.username)}
              </h3>
              <ChevronRight className="ml-1 h-4 w-4 text-gray-400 group-hover:text-primary" />
            </div>
            <p className="text-xs text-muted-foreground truncate">
              {account.note || '无备注'}
            </p>
          </a>
          <span className={`text-xs font-medium px-2 py-1 rounded-full flex-shrink-0 ${info.badge}`}>
            {info.text}
          </span>
        </div>

        <div className="mb-3">
          <div className="flex justify-between text-xs text-muted-foreground mb-1">
            <span>任务点</span>
            <span>{total ? `${completed} / ${total}` : '尚未开始'}</span>
          </div>
          <div className="w-full bg-gray-200 rounded-full h-2 overflow-hidden">
            <div
              className="bg-gradient-to-r from-blue-500 to-indigo-500 h-full transition-all duration-500"
              style={{ width: `${width}%` }}
            />
          </div>
        </div>

        <p className="text-xs text-muted-foreground truncate mb-4 min-h-[1rem]">
          {running && status.current_course
            ? `正在学习：${status.current_course}${status.current_chapter ? ` / ${status.current_chapter}` : ''}`
            : ' '}
        </p>

        <div className="flex space-x-2">
          {running ? (
            <Button variant="outline" size="sm" className="flex-1 text-red-600" onClick={() => onStop(account)} disabled={busy}>
              <Square className="mr-1 h-3.5 w-3.5" />
              停止
            </Button>
          ) : (
            <Button size="sm" className="flex-1" onClick={() => onStart(account)} disabled={busy}>
              {busy ? <Loader2 className="mr-1 h-3.5 w-3.5 animate-spin" /> : <Play className="mr-1 h-3.5 w-3.5" />}
              开始
            </Button>
          )}
          <Button variant="outline" size="sm" className="text-red-500 hover:text-red-600" onClick={() => onDelete(account)} disabled={busy}>
            <Trash2 className="h-3.5 w-3.5" />
          </Button>
        </div>
      </CardContent>
    </Card>
  );
};

const AccountListPage = () => {
  const [accounts, setAccounts] = useState([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

  const [form, setForm] = useState({ username: '', password: '', note: '' });
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState('');

  const [showGlobal, setShowGlobal] = useState(false);
  const [settings, setSettings] = useState(DEFAULT_SETTINGS);
  const [saving, setSaving] = useState(false);
  const [saveStatus, setSaveStatus] = useState('');

  const pollRef = useRef(null);

  const fetchAccounts = async () => {
    try {
      const response = await api.get('/accounts');
      if (response.data.status) {
        setAccounts(response.data.data || []);
      }
    } catch (err) {
      console.error('获取账号列表失败:', err);
    }
  };

  const fetchGlobalConfig = async () => {
    try {
      const response = await api.get('/config');
      if (response.data.status && response.data.data) {
        setSettings((prev) => ({ ...prev, ...response.data.data }));
      }
    } catch (err) {
      console.error('加载全局配置失败:', err);
    }
  };

  useEffect(() => {
    fetchAccounts();
    fetchGlobalConfig();
    pollRef.current = setInterval(fetchAccounts, 3000);
    return () => clearInterval(pollRef.current);
  }, []);

  const handleAdd = async () => {
    if (!form.username.trim() || !form.password) {
      setAddError('账号和密码不能为空');
      return;
    }
    setAdding(true);
    setAddError('');
    try {
      const response = await api.post('/accounts', {
        username: form.username.trim(),
        password: form.password,
        note: form.note.trim(),
      });
      if (response.data.status) {
        setForm({ username: '', password: '', note: '' });
        setNotice('账号添加成功（已通过登录验证）');
        fetchAccounts();
      }
    } catch (err) {
      setAddError(errorMessageOf(err, '添加失败'));
    } finally {
      setAdding(false);
    }
  };

  const runAction = async (fn, okMsg) => {
    setBusy(true);
    setNotice('');
    try {
      await fn();
      if (okMsg) setNotice(okMsg);
      fetchAccounts();
    } catch (err) {
      setNotice(errorMessageOf(err, '操作失败'));
    } finally {
      setBusy(false);
    }
  };

  const handleStart = (account) =>
    runAction(() => api.post(`/accounts/${encodeURIComponent(account.username)}/start`), '任务已启动');
  const handleStop = (account) =>
    runAction(() => api.post(`/accounts/${encodeURIComponent(account.username)}/stop`), '已发送停止指令，任务将在检查点停下');

  const handleDelete = (account) => {
    if (!window.confirm(`确定删除账号 ${maskPhone(account.username)} 吗？历史进度快照会保留。`)) return;
    runAction(() => api.delete(`/accounts/${encodeURIComponent(account.username)}`), '账号已删除');
  };

  const handleSaveGlobal = async () => {
    setSaving(true);
    setSaveStatus('');
    try {
      const response = await api.post('/config', settings);
      setSaveStatus(response.data.status ? '保存成功' : response.data.msg || '保存失败');
    } catch (err) {
      setSaveStatus(errorMessageOf(err, '保存请求失败'));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="p-6">
      <div className="max-w-7xl mx-auto">
        <div className="flex items-center justify-between mb-6">
          <div>
            <h1 className="text-3xl font-bold text-gray-900 flex items-center">
              <Users className="mr-3 h-8 w-8 text-primary" />
              账号管理
            </h1>
            <p className="text-muted-foreground mt-1">添加客户账号，逐个或全部启动刷课任务</p>
          </div>
          <div className="flex space-x-2">
            <Button variant="outline" onClick={() => runAction(() => api.post('/accounts/start-all'), '正在错峰启动全部账号')}>
              <PlayCircle className="mr-2 h-4 w-4" />
              全部启动
            </Button>
            <Button variant="outline" onClick={() => runAction(() => api.post('/accounts/stop-all'), '已向全部账号发送停止指令')}>
              <StopCircle className="mr-2 h-4 w-4" />
              全部停止
            </Button>
          </div>
        </div>

        {notice && (
          <div className="mb-4 p-3 bg-blue-50 border border-blue-200 rounded-lg text-sm text-blue-700">
            {notice}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            {accounts.length === 0 ? (
              <Card>
                <CardContent className="pt-6 text-center text-muted-foreground py-12">
                  还没有账号，先在右侧添加一个吧
                </CardContent>
              </Card>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {accounts.map((account) => (
                  <AccountCard
                    key={account.username}
                    account={account}
                    onStart={handleStart}
                    onStop={handleStop}
                    onDelete={handleDelete}
                    busy={busy}
                  />
                ))}
              </div>
            )}
          </div>

          <div className="lg:col-span-1 space-y-6">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center">
                  <UserPlus className="mr-2 h-5 w-5" />
                  添加账号
                </CardTitle>
                <CardDescription>添加时会先登录超星验证账号密码</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="space-y-2">
                  <Label htmlFor="new-username">手机号 / 账号</Label>
                  <Input
                    id="new-username"
                    value={form.username}
                    onChange={(e) => setForm({ ...form, username: e.target.value })}
                    placeholder="客户的超星登录账号"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="new-password">密码</Label>
                  <Input
                    id="new-password"
                    type="password"
                    value={form.password}
                    onChange={(e) => setForm({ ...form, password: e.target.value })}
                    placeholder="登录密码"
                  />
                </div>
                <div className="space-y-2">
                  <Label htmlFor="new-note">备注（可选）</Label>
                  <Input
                    id="new-note"
                    value={form.note}
                    onChange={(e) => setForm({ ...form, note: e.target.value })}
                    placeholder="例如：客户A / 某某学校"
                  />
                </div>
                {addError && (
                  <div className="p-2 bg-red-50 border border-red-200 rounded text-sm text-red-600">
                    {addError}
                  </div>
                )}
              </CardContent>
              <CardFooter>
                <Button className="w-full" onClick={handleAdd} disabled={adding}>
                  {adding ? <Loader2 className="mr-2 h-4 w-4 animate-spin" /> : <UserPlus className="mr-2 h-4 w-4" />}
                  {adding ? '正在验证登录...' : '验证并添加'}
                </Button>
              </CardFooter>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center">
                  <Settings className="mr-2 h-5 w-5" />
                  全局设置
                </CardTitle>
                <CardDescription>所有账号的默认配置，账号可单独覆盖</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <button
                  type="button"
                  onClick={() => setShowGlobal(!showGlobal)}
                  className="text-sm text-primary hover:text-primary/80 font-medium"
                >
                  {showGlobal ? '收起全局设置' : '展开全局设置'}
                </button>

                {showGlobal && (
                  <>
                    <div className="space-y-2">
                      <Label htmlFor="global-speed">播放倍速</Label>
                      <Input
                        id="global-speed"
                        type="number"
                        min="1"
                        max="2"
                        step="0.1"
                        value={settings.speed}
                        onChange={(e) => setSettings({ ...settings, speed: parseFloat(e.target.value) || 1.0 })}
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="global-jobs">并发章节数</Label>
                      <Input
                        id="global-jobs"
                        type="number"
                        min="1"
                        max="10"
                        value={settings.jobs}
                        onChange={(e) => setSettings({ ...settings, jobs: parseInt(e.target.value, 10) || 1 })}
                      />
                    </div>
                    <div className="space-y-2">
                      <Label htmlFor="global-notopen">未开放章节处理</Label>
                      <select
                        id="global-notopen"
                        className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm ring-offset-background focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        value={settings.notopen_action}
                        onChange={(e) => setSettings({ ...settings, notopen_action: e.target.value })}
                      >
                        <option value="retry">重试</option>
                        <option value="ask">询问</option>
                        <option value="continue">跳过</option>
                      </select>
                    </div>
                    <div className="pt-2 border-t">
                      <AdvancedSettings settings={settings} onChange={setSettings} />
                    </div>
                  </>
                )}
              </CardContent>
              <CardFooter className="flex flex-col space-y-2">
                <Button className="w-full" onClick={handleSaveGlobal} disabled={saving}>
                  <Save className="mr-2 h-4 w-4" />
                  {saving ? '保存中...' : '保存全局设置'}
                </Button>
                {saveStatus && <p className="text-xs text-muted-foreground">{saveStatus}</p>}
              </CardFooter>
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
};

export default AccountListPage;
