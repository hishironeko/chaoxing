import React, { useState, useEffect, useRef } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import Label from '../components/ui/Label';
import AdvancedSettings from '../components/AdvancedSettings';
import { Loader2, Save } from 'lucide-react';
import api from '../api/axios';
import { maskPhone, statusInfoOf, errorMessageOf, progressWidth } from '../lib/status';
import { Stagger, StaggerItem } from '../components/motion/Reveal';

const DEFAULT_SETTINGS = {
  speed: 1.0,
  jobs: 4,
  notopen_action: 'retry',
  tiku_config: {},
  ai_config: {},
  notification_config: {},
  ocr_config: {},
};

// 状态灯：本页面的视觉中心。运行中唯一使用呼吸动效的地方。
const Lamp = React.memo(({ status }) => {
  const color =
    status === 'running' ? 'bg-[#3E5BA9]'
    : status === 'completed' ? 'bg-[#22705B]'
    : status === 'error' ? 'bg-[#B3402F]'
    : status === 'interrupted' ? 'bg-[#C9970A]'
    : status === 'cancelled' || status === 'stopping' ? 'bg-[#9AA1AD]'
    : 'bg-transparent border border-[#9AA1AD]';
  return (
    <span
      className={`inline-block w-2 h-2 rounded-full shrink-0 ${color} ${status === 'running' ? 'lamp-running' : ''}`}
    />
  );
});

const AccountRow = ({ account, onStart, onStop, onDelete, busy }) => {
  const status = account.status || { status: 'idle' };
  const info = statusInfoOf(status.status);
  const stats = status.stats || {};
  const completed = stats.completed_tasks || 0;
  const total = stats.total_tasks || 0;
  const width = progressWidth(completed, total);
  const running = status.status === 'running';
  const stopping = status.status === 'stopping';
  const errored = status.status === 'error';
  // 进度条颜色编码状态：已完成绿、未完成黄、出错红
  const barColor = errored ? 'bg-[#B3402F]' : status.status === 'completed' ? 'bg-[#22705B]' : 'bg-[#C9970A]';

  return (
    <StaggerItem
      className={`flex flex-col lg:flex-row lg:items-center gap-3 px-5 py-4 border-b border-border last:border-b-0 bg-card ${
        errored ? 'border-l-2 border-l-[#B3402F]' : ''
      }`}
    >
      <div className="lg:w-52 shrink-0 min-w-0">
        <div className="flex items-center gap-2.5">
          <Lamp status={status.status} />
          <a
            href={`#/account/${encodeURIComponent(account.username)}`}
            className="font-semibold text-[#232D4D] truncate hover:underline underline-offset-2"
          >
            {maskPhone(account.username)}
          </a>
        </div>
        <p className="text-xs text-[#6B7280] mt-1 pl-[18px] truncate">
          {account.note || '无备注'}
        </p>
      </div>

      <div className="flex-1 min-w-0 lg:px-6">
        <div className="flex justify-between items-baseline text-xs mb-1.5 gap-4">
          <span className="text-[#6B7280] truncate" title={running && status.current_course ? `${status.current_course}${status.current_chapter ? ` / ${status.current_chapter}` : ''}` : undefined}>
            {running && status.current_course
              ? `正在学习：${status.current_course}${status.current_chapter ? ` / ${status.current_chapter}` : ''}`
              : ''}
          </span>
          <span className={`shrink-0 ${total ? 'text-[#232D4D] font-medium' : 'text-[#9AA1AD]'}`}>
            {total ? `${completed} / ${total}` : '尚未开始'}
          </span>
        </div>
        <div className="w-full h-1.5 bg-[#E2E4EA] rounded-full overflow-hidden">
          <div
            className={`h-full w-full rounded-full origin-left transition-transform duration-700 ease-[cubic-bezier(0.16,1,0.3,1)] ${barColor}`}
            style={{ transform: `scaleX(${width / 100})` }}
          />
        </div>
      </div>

      <div className="flex items-center gap-3 shrink-0">
        <span className={`text-xs px-2.5 py-1 rounded-full ${info.badge}`}>{info.text}</span>
        {running ? (
          <Button variant="outline" size="sm" className="text-[#B3402F]" onClick={() => onStop(account)} disabled={busy}>
            停止
          </Button>
        ) : stopping ? (
          <Button variant="outline" size="sm" disabled>
            停止中
          </Button>
        ) : (
          <Button size="sm" onClick={() => onStart(account)} disabled={busy}>
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : '开始'}
          </Button>
        )}
        <Button variant="ghost" size="sm" className="text-[#B3402F] hover:bg-[#F7E5E1]" onClick={() => onDelete(account)} disabled={busy}>
          删除
        </Button>
      </div>
    </StaggerItem>
  );
};

const AccountListPage = () => {
  const [accounts, setAccounts] = useState([]);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');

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
        setLoadError(false);
      }
    } catch (err) {
      console.error('获取账号列表失败:', err);
      setLoadError(true);
    } finally {
      setLoaded(true);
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

  const runningCount = accounts.filter((a) => (a.status || {}).status === 'running').length;

  return (
    <div className="p-6">
      <div className="max-w-6xl mx-auto">
        <div className="flex items-end justify-between mb-6">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-[#232D4D]">账号管理</h1>
            <p className="text-sm text-[#6B7280] mt-1">
              {accounts.length
                ? `${accounts.length} 个账号${runningCount ? `，${runningCount} 个运行中` : ''}，添加客户账号后逐个或全部启动`
                : '添加客户账号，逐个或全部启动刷课任务'}
            </p>
          </div>
          <div className="flex space-x-2">
            <Button variant="outline" size="sm" onClick={() => { window.location.hash = '#/add'; }}>
              添加账号
            </Button>
            {/* 主控开关：运行中显示「已启动」（点击全部停止），无运行显示「已停止」（点击全部启动） */}
            <Button
              variant="outline"
              size="sm"
              disabled={busy || accounts.length === 0}
              title={runningCount
                ? `正在运行 ${runningCount} 个账号，点击将全部停止`
                : '当前没有运行中的账号，点击将全部启动'}
              className={runningCount ? 'text-[#B3402F] border-[#E3B7B0] hover:bg-[#F7E5E1]' : 'text-[#3E5BA9]'}
              onClick={() => runAction(
                runningCount ? api.post('/accounts/stop-all') : api.post('/accounts/start-all'),
                runningCount ? '已向全部账号发送停止指令' : '正在错峰启动全部账号',
              )}
            >
              <span
                className={`inline-block w-2 h-2 rounded-full mr-1.5 ${runningCount ? 'bg-[#B3402F] lamp-running' : 'bg-transparent border border-[#9AA1AD]'}`}
              />
              {runningCount ? '已启动' : '已停止'}
            </Button>
          </div>
        </div>

        {notice && (
          <div aria-live="polite" className="mb-4 px-4 py-3 border border-[#C9CFDD] bg-[#E5E9F4] rounded-lg text-sm text-[#33498C]">
            {notice}
          </div>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            {!loaded ? (
              /* 首次加载骨架：避免把「加载中」误显示成「没有账号」 */
              <div className="border border-border bg-card rounded-lg overflow-hidden" aria-hidden="true">
                {[0, 1].map((i) => (
                  <div key={i} className="flex items-center gap-6 px-5 py-4 border-b border-border last:border-b-0">
                    <div className="lg:w-52 shrink-0 space-y-2">
                      <div className="h-4 w-24 rounded bg-[#E2E4EA] animate-pulse" />
                      <div className="h-3 w-16 rounded bg-[#EDEEF2] animate-pulse" />
                    </div>
                    <div className="flex-1 space-y-2">
                      <div className="h-3 w-full rounded bg-[#EDEEF2] animate-pulse" />
                      <div className="h-1.5 w-4/5 rounded bg-[#E2E4EA] animate-pulse" />
                    </div>
                    <div className="h-8 w-24 rounded-md bg-[#EDEEF2] animate-pulse" />
                  </div>
                ))}
              </div>
            ) : loadError ? (
              <div aria-live="polite" className="border border-[#E3B7B0] bg-[#F7E5E1] rounded-lg px-6 py-12 text-center text-[#9C3223]">
                账号列表加载失败，请确认服务是否在运行，稍后自动重试
              </div>
            ) : accounts.length === 0 ? (
              <div className="border border-dashed border-[#C9CFDD] rounded-lg px-6 py-16 text-center text-[#6B7280]">
                还没有账号，点击右上角「添加账号」
              </div>
            ) : (
              <Stagger className="border border-border bg-card rounded-lg overflow-hidden">
                {accounts.map((account) => (
                  <AccountRow
                    key={account.username}
                    account={account}
                    onStart={handleStart}
                    onStop={handleStop}
                    onDelete={handleDelete}
                    busy={busy}
                  />
                ))}
              </Stagger>
            )}
          </div>

          <div className="lg:col-span-1 space-y-6">
                        <Card>
              <CardHeader>
                <CardTitle className="text-base">全局设置</CardTitle>
                <CardDescription>所有账号的默认配置，账号可单独覆盖</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <button
                  type="button"
                  onClick={() => setShowGlobal(!showGlobal)}
                  className="text-sm text-[#3E5BA9] hover:text-[#232D4D] font-medium"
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
                        className="flex h-10 w-full rounded border border-input bg-card px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-ring"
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
                {saveStatus && <p className="text-xs text-[#6B7280]">{saveStatus}</p>}
              </CardFooter>
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
};

export default AccountListPage;
