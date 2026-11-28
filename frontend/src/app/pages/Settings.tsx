import { useState, useEffect } from 'react';
import { motion } from 'motion/react';
import { User, Bell, AlertTriangle, Monitor, LogOut, Save, Loader2, Check } from 'lucide-react';
import { authService } from '../lib/auth';
import { useTheme } from '../contexts/ThemeContext';

type SettingsSection = 'profile' | 'notifications' | 'recommendation-alerts' | 'appearance' | 'account';

interface UserPreferences {
  enableRecommendationNotifications: boolean;
  strongMatchAlerts: boolean;
}

const DEFAULT_PREFERENCES: UserPreferences = {
  enableRecommendationNotifications: true,
  strongMatchAlerts: true,
};

const STORAGE_KEY = 'careerai_user_preferences';

export function Settings() {
  const user = authService.getUser();
  const { theme, setTheme } = useTheme();
  const [activeSection, setActiveSection] = useState<SettingsSection>('profile');
  const [preferences, setPreferences] = useState<UserPreferences>(DEFAULT_PREFERENCES);
  const [isSaving, setIsSaving] = useState(false);
  const [saveSuccess, setSaveSuccess] = useState(false);
  const [profileName, setProfileName] = useState(user?.name || '');
  const [profileEmail, setProfileEmail] = useState(user?.email || '');

  // Load preferences from localStorage on mount
  useEffect(() => {
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (stored) {
        const parsed = JSON.parse(stored);
        setPreferences({ ...DEFAULT_PREFERENCES, ...parsed });
      }
    } catch {
      // Fallback to defaults
    }
  }, []);

  // Save preferences to localStorage
  const handleSavePreferences = async () => {
    setIsSaving(true);
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(preferences));
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 2000);
    } catch (error) {
      console.error('Failed to save preferences:', error);
    } finally {
      setIsSaving(false);
    }
  };

  // Handle theme change using global context
  const handleThemeChange = (newTheme: 'light' | 'dark' | 'system') => {
    setTheme(newTheme);
  };

  // Handle notification preferences change
  const handleNotificationToggle = (key: keyof UserPreferences, value: boolean) => {
    setPreferences(prev => ({ ...prev, [key]: value }));
  };

  // Handle profile update
  const handleProfileUpdate = async () => {
    setIsSaving(true);
    try {
      // In a real app, this would call an API to update the user profile
      // For now, we just update localStorage and the auth service
      const updatedUser = { ...user, name: profileName, email: profileEmail };
      localStorage.setItem('user', JSON.stringify(updatedUser));
      setSaveSuccess(true);
      setTimeout(() => setSaveSuccess(false), 2000);
    } catch (error) {
      console.error('Failed to update profile:', error);
    } finally {
      setIsSaving(false);
    }
  };

  const sections: { id: SettingsSection; label: string; icon: React.ComponentType<{ className?: string }> }[] = [
    { id: 'profile', label: 'Profile', icon: User },
    { id: 'notifications', label: 'Notifications', icon: Bell },
    { id: 'recommendation-alerts', label: 'Recommendation Alerts', icon: AlertTriangle },
    { id: 'appearance', label: 'Appearance', icon: Monitor },
    { id: 'account', label: 'Account', icon: LogOut },
  ];

  return (
    <div className="flex h-screen overflow-hidden">
      <aside className="w-64 glass-card border-r border-white/10 flex flex-col hidden lg:flex">
        <div className="p-6 border-b border-white/10">
          <h2 className="text-xl font-bold gradient-text">Settings</h2>
        </div>
        <nav className="flex-1 p-4 space-y-2 overflow-y-auto">
          {sections.map((section) => {
            const Icon = section.icon;
            const isActive = activeSection === section.id;
            return (
              <button
                key={section.id}
                onClick={() => setActiveSection(section.id)}
                className={`w-full flex items-center gap-3 px-4 py-3 rounded-xl transition-all text-left ${
                  isActive
                    ? 'bg-gradient-to-r from-blue-500/20 to-purple-500/20 border border-blue-500/30 text-white'
                    : 'hover:bg-white/5 text-white/70'
                }`}
              >
                <Icon className={`w-5 h-5 ${isActive ? 'text-blue-400' : 'text-white/60'}`} />
                <span className="text-sm font-medium">{section.label}</span>
              </button>
            );
          })}
        </nav>
        <div className="p-4 border-t border-white/10">
          <button
            onClick={() => authService.logout()}
            className="w-full flex items-center gap-3 px-4 py-3 rounded-xl hover:bg-red-500/20 text-red-500 transition-colors text-sm"
          >
            <LogOut className="w-4 h-4" />
            Logout
          </button>
        </div>
      </aside>

      <div className="flex-1 flex flex-col overflow-hidden">
        <TopbarSettings onNavigate={(section) => setActiveSection(section)} />
        <main className="flex-1 overflow-y-auto p-8 lg:ml-0">
          <motion.div
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3 }}
            className="max-w-3xl mx-auto"
          >
            <div className="mb-8">
              <h1 className="text-3xl font-bold gradient-text mb-2">Settings</h1>
              <p className="text-white/60">Manage your account preferences and notification settings</p>
            </div>

            {activeSection === 'profile' && (
              <SettingsCard title="Profile" description="Update your personal information">
                <div className="space-y-6">
                  <div>
                    <label className="block text-sm font-medium text-white/70 mb-2">Full Name</label>
                    <input
                      type="text"
                      value={profileName}
                      onChange={(e) => setProfileName(e.target.value)}
                      className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-white placeholder-white/40 focus:outline-none focus:border-blue-500/50 transition-colors"
                    />
                  </div>
                  <div>
                    <label className="block text-sm font-medium text-white/70 mb-2">Email Address</label>
                    <input
                      type="email"
                      value={profileEmail}
                      onChange={(e) => setProfileEmail(e.target.value)}
                      className="w-full bg-white/5 border border-white/10 rounded-xl px-4 py-3 text-white placeholder-white/40 focus:outline-none focus:border-blue-500/50 transition-colors"
                    />
                  </div>
                  <div className="flex items-center gap-4 pt-4 border-t border-white/10">
                    <button
                      onClick={handleProfileUpdate}
                      disabled={isSaving}
                      className="flex items-center gap-2 px-6 py-3 bg-gradient-to-r from-blue-500 to-purple-500 rounded-xl font-medium text-white hover:from-blue-600 hover:to-purple-600 transition-all disabled:opacity-50 disabled:cursor-not-allowed"
                    >
                      {isSaving ? (
                        <>
                          <Loader2 className="w-4 h-4 animate-spin" />
                          Saving...
                        </>
                      ) : saveSuccess ? (
                        <>
                          <Check className="w-4 h-4" />
                          Saved
                        </>
                      ) : (
                        <>
                          <Save className="w-4 h-4" />
                          Save Changes
                        </>
                      )}
                    </button>
                  </div>
                </div>
              </SettingsCard>
            )}

            {activeSection === 'notifications' && (
              <SettingsCard title="Notifications" description="Control how you receive notifications">
                <div className="space-y-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="font-medium text-white">Recommendation Notifications</h3>
                      <p className="text-sm text-white/50 mt-1">Receive alerts when new internship matches are found</p>
                    </div>
                    <label className="relative inline-flex items-center cursor-pointer">
                      <input
                        type="checkbox"
                        checked={preferences.enableRecommendationNotifications}
                        onChange={(e) => handleNotificationToggle('enableRecommendationNotifications', e.target.checked)}
                        className="sr-only peer"
                      />
                      <div className="w-11 h-6 bg-white/10 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-500/30 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-500"></div>
                    </label>
                  </div>
                </div>
              </SettingsCard>
            )}

            {activeSection === 'recommendation-alerts' && (
              <SettingsCard title="Recommendation Alerts" description="Fine-tune when you get notified about matches">
                <div className="space-y-6">
                  <div className="flex items-center justify-between">
                    <div>
                      <h3 className="font-medium text-white">Strong Match Alerts</h3>
                      <p className="text-sm text-white/50 mt-1">Get notified only for high-confidence matches (≥80% match)</p>
                    </div>
                    <label className="relative inline-flex items-center cursor-pointer">
                      <input
                        type="checkbox"
                        checked={preferences.strongMatchAlerts}
                        onChange={(e) => handleNotificationToggle('strongMatchAlerts', e.target.checked)}
                        className="sr-only peer"
                      />
                      <div className="w-11 h-6 bg-white/10 peer-focus:outline-none peer-focus:ring-4 peer-focus:ring-blue-500/30 rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-gray-300 after:border after:rounded-full after:h-5 after:w-5 after:transition-all peer-checked:bg-blue-500"></div>
                    </label>
                  </div>
                </div>
              </SettingsCard>
            )}

            {activeSection === 'appearance' && (
              <SettingsCard title="Appearance" description="Customize how CareerAI looks on your device">
                <div className="space-y-6">
                  <div>
                    <label className="block text-sm font-medium text-white/70 mb-4">Theme</label>
                    <div className="grid grid-cols-3 gap-4">
                      {(['light', 'dark', 'system'] as const).map((t) => (
                        <button
                          key={t}
                          onClick={() => handleThemeChange(t)}
                          className={`relative p-4 rounded-xl border-2 transition-all ${
                            theme === t
                              ? 'border-blue-500/50 bg-blue-500/10'
                              : 'border-white/10 hover:border-white/20'
                          }`}
                        >
                          <div className={`w-full h-16 rounded-lg border border-white/10 ${
                            t === 'light' ? 'bg-white' : t === 'dark' ? 'bg-gray-900' : 'bg-gradient-to-r from-white to-gray-900'
                          }`} />
                          <div className="mt-3 text-center">
                            <p className="font-medium text-white capitalize">{t}</p>
                            <p className="text-xs text-white/50 mt-1">
                              {t === 'light' ? 'Always light' : t === 'dark' ? 'Always dark' : 'Match system'}
                            </p>
                          </div>
                          {theme === t && (
                            <div className="absolute top-2 right-2 w-5 h-5 bg-blue-500 rounded-full flex items-center justify-center">
                              <Check className="w-3 h-3 text-white" />
                            </div>
                          )}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </SettingsCard>
            )}

            {activeSection === 'account' && (
              <SettingsCard title="Account" description="Manage your account security and data">
                <div className="space-y-6">
                  <div className="p-4 glass-card rounded-xl border border-white/10">
                    <h3 className="font-medium text-white mb-2">Danger Zone</h3>
                    <p className="text-sm text-white/60 mb-4">Once you delete your account, there is no going back. Please be certain.</p>
                    <button
                      onClick={() => authService.logout()}
                      className="flex items-center gap-2 px-6 py-3 bg-red-500/20 border border-red-500/30 rounded-xl font-medium text-red-500 hover:bg-red-500/30 transition-all"
                    >
                      <LogOut className="w-4 h-4" />
                      Logout
                    </button>
                  </div>
                </div>
              </SettingsCard>
            )}
          </motion.div>
        </main>
      </div>
    </div>
  );
}

function SettingsCard({ title, description, children }: { title: string; description: string; children: React.ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      className="glass-card border border-white/10 rounded-2xl p-6"
    >
      <div className="mb-6">
        <h2 className="text-xl font-semibold text-white">{title}</h2>
        <p className="text-white/60 mt-1">{description}</p>
      </div>
      {children}
    </motion.div>
  );
}

function TopbarSettings({ onNavigate }: { onNavigate: (section: SettingsSection) => void }) {
  const user = authService.getUser();
  const initials = user?.name
    ? user.name.split(' ').map((n: string) => n[0]).join('').toUpperCase().slice(0, 2)
    : 'U';

  return (
    <div className="h-20 glass-card border-b border-white/10 flex items-center justify-between px-8">
      <div className="flex items-center gap-4">
        <button
          onClick={() => onNavigate('profile')}
          className="p-2 glass-card rounded-xl hover:bg-white/10 transition-colors lg:hidden"
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 6h16M4 12h16M4 18h16" />
          </svg>
        </button>
        <h1 className="text-xl font-bold gradient-text hidden sm:block">Settings</h1>
      </div>
      <div className="flex items-center gap-3">
        <span className="text-sm text-white/70 hidden md:block">{user?.name || 'User'}</span>
        <div className="w-10 h-10 rounded-full bg-gradient-to-r from-blue-500 to-purple-500 flex items-center justify-center font-bold text-sm">
          {initials}
        </div>
      </div>
    </div>
  );
}