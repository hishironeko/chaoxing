import React, { useState } from 'react';
import { Card, CardHeader, CardTitle, CardDescription, CardContent, CardFooter } from '../components/ui/Card';
import Button from '../components/ui/Button';
import Input from '../components/ui/Input';
import Label from '../components/ui/Label';
import { Loader2, UserPlus } from 'lucide-react';
import api from '../api/axios';
import { errorMessageOf } from '../lib/status';

const AccountAddPage = () => {
  const [form, setForm] = useState({ username: '', password: '', note: '' });
  const [adding, setAdding] = useState(false);
  const [addError, setAddError] = useState('');
  const [notice, setNotice] = useState('');

  const handleAdd = async () => {
    if (!form.username.trim() || !form.password) {
      setAddError('账号和密码不能为空');
      return;
    }
    setAdding(true);
    setAddError('');
    setNotice('');
    try {
      const response = await api.post('/accounts', {
        username: form.username.trim(),
        password: form.password,
        note: form.note.trim(),
      });
      if (response.data.status) {
        window.location.hash = '#/';
      }
    } catch (err) {
      setAddError(errorMessageOf(err, '添加失败'));
    } finally {
      setAdding(false);
    }
  };

  return (
    <div className="p-6">
      <div className="max-w-md mx-auto">
        <h1 className="text-2xl font-bold tracking-tight text-[#232D4D]">添加账号</h1>
        <p className="text-sm text-[#6B7280] mt-1 mb-6">添加时会先登录超星验证账号密码，验证通过才会保存</p>

        {notice && (
          <div className="mb-4 px-4 py-3 border border-[#C9CFDD] bg-[#E5E9F4] rounded-lg text-sm text-[#33498C]">
            {notice}
          </div>
        )}

        <Card>
          <CardContent className="pt-6 space-y-4">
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
                onKeyDown={(e) => e.key === 'Enter' && handleAdd()}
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
              <div className="p-2 bg-[#F7E5E1] rounded-md text-sm text-[#9C3223]">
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
      </div>
    </div>
  );
};

export default AccountAddPage;
