import { useEffect, useState } from 'react';
import { Outlet, useNavigate } from 'react-router';
import { Sidebar } from './Sidebar';
import { Topbar } from './Topbar';
import { BoltAI } from './BoltAI';
import { authService } from '../lib/auth';

export function MainLayout() {
  const navigate = useNavigate();
  const [mobileSidebarOpen, setMobileSidebarOpen] = useState(false);

  useEffect(() => {
    let active = true;

    const validateSession = async () => {
      if (!authService.isLoggedIn()) {
        navigate('/login', { replace: true });
        return;
      }
      try {
        const user = await authService.getMe();
        if (active) {
          localStorage.setItem('user', JSON.stringify(user));
        }
      } catch {
        // The API interceptor clears invalid credentials and redirects.
      }
    };

    validateSession();
    return () => { active = false; };
  }, [navigate]);

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Desktop Sidebar */}
      <div className="hidden lg:block">
        <Sidebar />
      </div>

      {/* Mobile Sidebar Overlay */}
      {mobileSidebarOpen && (
        <div className="lg:hidden fixed inset-0 z-50 flex">
          <div
            className="absolute inset-0 bg-black/50 backdrop-blur-sm"
            onClick={() => setMobileSidebarOpen(false)}
          />
          <div className="relative z-10 w-72 max-w-[80vw]">
            <Sidebar onClose={() => setMobileSidebarOpen(false)} />
          </div>
        </div>
      )}

      <div className="flex-1 flex flex-col overflow-hidden">
        <Topbar onMenuClick={() => setMobileSidebarOpen(true)} />
        <main className="flex-1 overflow-y-auto p-4 sm:p-8" style={{ position: 'relative', zIndex: 1 }}>
          <Outlet />
        </main>
      </div>
      <BoltAI />
    </div>
  );
}


