import React, { useState, useEffect } from 'react';
import AccountListPage from './pages/AccountListPage';
import AccountDetailPage from './pages/AccountDetailPage';
import QueryPage from './pages/QueryPage';
import AccountAddPage from './pages/AccountAddPage';
import { PageFade } from './components/motion/Reveal';

const parseHash = () => {
  const hash = window.location.hash || '#/';
  const detail = hash.match(/^#\/account\/(.+)$/);
  if (detail) {
    return { page: 'detail', username: decodeURIComponent(detail[1]) };
  }
  if (hash.startsWith('#/query')) {
    return { page: 'query' };
  }
  if (hash.startsWith('#/add')) {
    return { page: 'add' };
  }
  return { page: 'list' };
};

const NavLink = ({ href, active, children }) => (
  <a
    href={href}
    className={`h-14 inline-flex items-center border-b-2 -mb-px text-sm transition-colors ${
      active
        ? 'border-[#232D4D] text-[#232D4D] font-semibold'
        : 'border-transparent text-[#6B7280] hover:text-[#232D4D]'
    }`}
  >
    {children}
  </a>
);

function App() {
  const [route, setRoute] = useState(parseHash);

  useEffect(() => {
    const onHashChange = () => setRoute(parseHash());
    window.addEventListener('hashchange', onHashChange);
    return () => window.removeEventListener('hashchange', onHashChange);
  }, []);

  return (
    <div className="min-h-dvh">
      <header className="bg-background border-b border-border sticky top-0 z-20">
        <div className="border-b-2 border-[#232D4D]">
          <div className="max-w-6xl mx-auto px-6 flex items-center justify-between">
            <a href="#/" className="text-[15px] font-bold tracking-tight text-[#232D4D]">
              超星多账号刷课
            </a>
            <nav className="flex items-center space-x-6">
              <NavLink href="#/" active={route.page === 'list' || route.page === 'detail'}>
                账号管理
              </NavLink>
              <NavLink href="#/query" active={route.page === 'query'}>
                客户查询
              </NavLink>
            </nav>
          </div>
        </div>
      </header>

      <PageFade key={`${route.page}-${route.username || ''}`}>
        {route.page === 'list' && <AccountListPage />}
        {route.page === 'detail' && (
          <AccountDetailPage key={route.username} username={route.username} />
        )}
        {route.page === 'query' && <QueryPage />}
        {route.page === 'add' && <AccountAddPage />}
      </PageFade>
    </div>
  );
}

export default App;
