import React, { useState, useEffect } from 'react';
import AccountListPage from './pages/AccountListPage';
import AccountDetailPage from './pages/AccountDetailPage';
import QueryPage from './pages/QueryPage';
import { Users, Search } from 'lucide-react';

const parseHash = () => {
  const hash = window.location.hash || '#/';
  const detail = hash.match(/^#\/account\/(.+)$/);
  if (detail) {
    return { page: 'detail', username: decodeURIComponent(detail[1]) };
  }
  if (hash.startsWith('#/query')) {
    return { page: 'query' };
  }
  return { page: 'list' };
};

const NavLink = ({ href, active, children }) => (
  <a
    href={href}
    className={`flex items-center px-3 py-2 rounded-md text-sm font-medium transition-colors ${
      active
        ? 'bg-primary/10 text-primary'
        : 'text-muted-foreground hover:text-gray-900 hover:bg-gray-100'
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
    <div className="App min-h-screen bg-gradient-to-br from-blue-50 to-indigo-100">
      <header className="bg-white/80 backdrop-blur border-b border-gray-200 sticky top-0 z-20">
        <div className="max-w-7xl mx-auto px-6 h-14 flex items-center justify-between">
          <a href="#/" className="text-lg font-bold text-gray-900">
            超星多账号刷课
          </a>
          <nav className="flex items-center space-x-2">
            <NavLink href="#/" active={route.page === 'list' || route.page === 'detail'}>
              <Users className="mr-1.5 h-4 w-4" />
              账号管理
            </NavLink>
            <NavLink href="#/query" active={route.page === 'query'}>
              <Search className="mr-1.5 h-4 w-4" />
              客户查询
            </NavLink>
          </nav>
        </div>
      </header>

      {route.page === 'list' && <AccountListPage />}
      {route.page === 'detail' && (
        <AccountDetailPage key={route.username} username={route.username} />
      )}
      {route.page === 'query' && <QueryPage />}
    </div>
  );
}

export default App;
