import React, { useState } from 'react';
import Login from './components/Login';
import CourseSelection from './components/CourseSelection';
import StudyProgress from './components/StudyProgress';
import api from './api/axios';

const USER_INFO_KEY = 'chaoxing_user_info';

const loadStoredUser = () => {
  try {
    const raw = localStorage.getItem(USER_INFO_KEY);
    if (!raw) return null;
    const info = JSON.parse(raw);
    return info && info.username ? info : null;
  } catch {
    return null;
  }
};

function App() {
  const [userInfo, setUserInfo] = useState(loadStoredUser);
  const [step, setStep] = useState(userInfo ? 'courses' : 'login');
  const [taskId, setTaskId] = useState(null);

  const handleLoginSuccess = (info) => {
    localStorage.setItem(USER_INFO_KEY, JSON.stringify(info));
    setUserInfo(info);
    setStep('courses');
  };

  const handleStartStudy = async (settings) => {
    try {
      const response = await api.post('/start', {
        username: userInfo.username,
        password: userInfo.password,
        ...settings,
      });

      if (response.data.status) {
        setTaskId(response.data.data.task_id);
        setStep('progress');
      }
    } catch (err) {
      console.error('启动学习任务失败:', err);
      alert('启动学习任务失败，请重试');
    }
  };

  const handleLogout = () => {
    localStorage.removeItem(USER_INFO_KEY);
    setUserInfo(null);
    setTaskId(null);
    setStep('login');
  };

  const handleBackToHome = () => {
    setTaskId(null);
    setStep('courses');
  };

  return (
    <div className="App">
      {step === 'login' && <Login onLoginSuccess={handleLoginSuccess} />}
      {step === 'courses' && (
        <CourseSelection
          userInfo={userInfo}
          onStartStudy={handleStartStudy}
          onLogout={handleLogout}
        />
      )}
      {step === 'progress' && taskId && (
        <StudyProgress taskId={taskId} onBack={handleBackToHome} />
      )}
    </div>
  );
}

export default App;
