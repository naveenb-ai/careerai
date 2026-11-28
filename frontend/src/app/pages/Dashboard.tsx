import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router';
import { authService } from '../lib/auth';
import { applicationService, resumeService } from '../lib/services';
import { GlassCard } from '../components/GlassCard';
import { motion } from 'motion/react';
import {
  TrendingUp,
  Briefcase,
  FileText,
  Target,
  Calendar,
  Award,
} from 'lucide-react';
import {
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
} from 'recharts';

export function Dashboard() {
  const navigate = useNavigate();
  const user = authService.getUser();

  const [stats, setStats] = useState([
    { label: 'Applications Sent', value: '0', change: '', icon: FileText, gradient: 'blue' },
    { label: 'Interviews Scheduled', value: '0', change: '', icon: Calendar, gradient: 'purple' },
    { label: 'Offers Received', value: '0', change: '', icon: Award, gradient: 'cyan' },
    { label: 'Response Rate', value: '0%', change: '', icon: TrendingUp, gradient: 'blue' },
  ]);

  const [skillsData, setSkillsData] = useState<{ name: string }[]>([]);
  const [applicationTrendData, setApplicationTrendData] = useState<{ month: string; applications: number }[]>([]);
  const [applicationError, setApplicationError] = useState(false);
  const [resumeError, setResumeError] = useState(false);

  const [statusData, setStatusData] = useState([
    { name: 'Applied', value: 0, color: '#3B82F6' },
    { name: 'Interview', value: 0, color: '#8B5CF6' },
    { name: 'Offer', value: 0, color: '#06B6D4' },
    { name: 'Rejected', value: 0, color: '#EF4444' },
  ]);

  const [recentActivity, setRecentActivity] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadDashboardData();
  }, []);

  const loadDashboardData = async () => {
    try {
      // Load applications belonging to the authenticated user.
      setApplicationError(false);
      const appsData = await applicationService.getAll();
      const apps = appsData.applications || [];
      const trendByMonth = new Map<string, number>();
      apps
        .filter((a: any) => a.status !== 'saved' && a.applied_at)
        .forEach((a: any) => {
          const date = new Date(a.applied_at);
          if (Number.isNaN(date.getTime())) return;
          const month = date.toLocaleDateString(undefined, { month: 'short', year: 'numeric' });
          trendByMonth.set(month, (trendByMonth.get(month) || 0) + 1);
        });
      setApplicationTrendData(
        Array.from(trendByMonth, ([month, applications]) => ({ month, applications }))
          .sort((a, b) => new Date(a.month).getTime() - new Date(b.month).getTime())
      );

      const applied = apps.filter((a: any) => a.status === 'applied').length;
      const interviews = apps.filter((a: any) => a.status === 'interview').length;
      const offers = apps.filter((a: any) => a.status === 'offer').length;
      const rejected = apps.filter((a: any) => a.status === 'rejected').length;
      const total = apps.length;
      const responseRate = total > 0 ? Math.round(((interviews + offers) / total) * 100) : 0;

      setStats([
        { label: 'Applications Sent', value: String(total), change: '', icon: FileText, gradient: 'blue' },
        { label: 'Interviews Scheduled', value: String(interviews), change: '', icon: Calendar, gradient: 'purple' },
        { label: 'Offers Received', value: String(offers), change: '', icon: Award, gradient: 'cyan' },
        { label: 'Response Rate', value: `${responseRate}%`, change: '', icon: TrendingUp, gradient: 'blue' },
      ]);

      setStatusData([
        { name: 'Applied', value: applied || 0, color: '#3B82F6' },
        { name: 'Interview', value: interviews || 0, color: '#8B5CF6' },
        { name: 'Offer', value: offers || 0, color: '#06B6D4' },
        { name: 'Rejected', value: rejected || 0, color: '#EF4444' },
      ]);

      // Recent activity from applications
      const recent = apps.slice(0, 3).map((a: any) => ({
        type: a.status === 'interview' ? 'interview' : a.status === 'offer' ? 'offer' : 'application',
        company: a.internship?.company || 'Company',
        position: a.internship?.title || 'Position',
        time: new Date(a.updated_at).toLocaleDateString(),
      }));
      setRecentActivity(recent);
    } catch (err) {
      setApplicationError(true);
    }

    try {
      // The resume endpoint exposes the authenticated user's resume metadata,
      // including file URL and score when available. Skills are loaded from the
      // existing career-analysis endpoint, which returns present_skills.
      setResumeError(false);
      const resume = await resumeService.getMyResume();
      const analysis = await resumeService.careerAnalysis();
      const presentSkills = Array.isArray(analysis?.present_skills) ? analysis.present_skills : [];
      setSkillsData(presentSkills.slice(0, 4).map((name: string) => ({ name })));
    } catch (err) {
      setResumeError(true);
      setSkillsData([]);
    }

    setLoading(false);
  };

  return (
    <div className="space-y-8 pb-8 [&::-webkit-scrollbar]:hidden">
      {/* Header */}
      <div>
        <h1 className="text-4xl font-bold mb-2 gradient-text">
          Welcome back, {user?.name?.split(' ')[0] || 'there'}! 👋
        </h1>
        <p style={{ color: 'var(--foreground-secondary)' }}>
          Here's what's happening with your career journey
        </p>
      </div>

      {/* Stats Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 sm:gap-6">
        {stats.map((stat, idx) => {
          const Icon = stat.icon;
          return (
            <GlassCard key={idx} hover gradient={stat.gradient as any} className="p-4 sm:p-6">
              <div className="flex items-start justify-between">
                <div>
                  <p className="text-sm mb-1" style={{ color: 'var(--foreground-secondary)' }}>{stat.label}</p>
                  <h3 className="text-2xl sm:text-3xl font-bold mb-1">{stat.value}</h3>
                  <p className="text-green-400 text-sm">{stat.change} from last month</p>
                </div>
                <div className="p-2 sm:p-3 bg-white/10 rounded-xl">
                  <Icon className="w-5 sm:w-6 h-5 sm:h-6 text-white/80" />
                </div>
              </div>
            </GlassCard>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 sm:gap-6">
        {/* Application Trends */}
        <GlassCard className="lg:col-span-2">
          <h3 className="text-lg sm:text-xl font-semibold mb-4 sm:mb-6">Application Trends</h3>
          {applicationError ? (
            <p className="text-sm py-12 text-center" style={{ color: 'var(--foreground-secondary)' }}>
              Application data is unavailable right now.
            </p>
          ) : applicationTrendData.length === 0 ? (
            <p className="text-sm py-12 text-center" style={{ color: 'var(--foreground-secondary)' }}>
              Not enough data yet.
            </p>
          ) : (
          <div className="w-full" style={{ height: 'min(60vh, 300px)' }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={applicationTrendData}>
                <defs>
                  <linearGradient id="colorApplications" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#3B82F6" stopOpacity={0.3} />
                    <stop offset="95%" stopColor="#3B82F6" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.1)" />
                <XAxis dataKey="month" stroke="rgba(255,255,255,0.6)" />
                <YAxis stroke="rgba(255,255,255,0.6)" />
                <Tooltip
                  content={({ active, payload, label }) => {
                    if (active && payload && payload.length) {
                      return (
                        <div className="bg-[#0D0D1A] border border-white/10 rounded-xl p-3 shadow-lg bg-opacity-95">
                          <p className="text-white font-medium mb-1">{`${label}`}</p>
                          {payload.map((entry: any, index: number) => (
                            <p key={`item-${index}`} style={{ color: entry.color || '#3B82F6' }} className="text-sm font-semibold">
                              {`${entry.name}: ${entry.value}`}
                            </p>
                          ))}
                        </div>
                      );
                    }
                    return null;
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="applications"
                  stroke="#3B82F6"
                  strokeWidth={2}
                  fillOpacity={1}
                  fill="url(#colorApplications)"
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          )}
        </GlassCard>

        {/* Application Status */}
        <GlassCard>
          <h3 className="text-lg sm:text-xl font-semibold mb-4 sm:mb-6">Application Status</h3>
          <div className="w-full" style={{ height: 'min(60vh, 300px)' }}>
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={statusData}
                  cx="50%"
                  cy="50%"
                  innerRadius={60}
                  outerRadius={100}
                  paddingAngle={5}
                  dataKey="value"
                >
                  {statusData.map((entry, index) => (
                    <Cell key={`cell-${index}`} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  content={({ active, payload }) => {
                    if (active && payload && payload.length) {
                      return (
                        <div className="bg-[#0D0D1A] border border-white/10 rounded-xl p-3 shadow-lg bg-opacity-95">
                          {payload.map((entry: any, index: number) => (
                            <p key={`item-${index}`} style={{ color: entry.payload.color || entry.color }} className="text-sm font-semibold">
                              {`${entry.name}: ${entry.value}`}
                            </p>
                          ))}
                        </div>
                      );
                    }
                    return null;
                  }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <div className="grid grid-cols-2 gap-2 mt-4">
            {statusData.map((item, idx) => (
              <div key={idx} className="flex items-center gap-2">
                <div
                  className="w-3 h-3 rounded-full"
                  style={{ backgroundColor: item.color }}
                />
                <span className="text-sm" style={{ color: 'var(--foreground-secondary)' }}>{item.name}</span>
              </div>
            ))}
          </div>
        </GlassCard>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 sm:gap-6">
        {/* Skills Progress */}
        <GlassCard className="lg:col-span-2 p-4 sm:p-6">
          <h3 className="text-lg sm:text-xl font-semibold mb-4 sm:mb-6">Resume Skills</h3>
          {resumeError ? (
            <p className="text-sm py-8" style={{ color: 'var(--foreground-secondary)' }}>
              Resume skill data is unavailable right now.
            </p>
          ) : skillsData.length === 0 ? (
            <p className="text-sm py-8" style={{ color: 'var(--foreground-secondary)' }}>
              Not enough data yet. Analyze a resume to see your skills.
            </p>
          ) : (
          <div className="space-y-4">
            {skillsData.map((skill) => (
              <div key={skill.name} className="flex items-center gap-3">
                <div className="w-2 h-2 rounded-full bg-gradient-to-r from-blue-500 to-purple-500" />
                <span className="text-sm">{skill.name}</span>
              </div>
            ))}
          </div>
          )}
        </GlassCard>

        {/* Recent Activity */}
        <GlassCard className="p-4 sm:p-6">
          <h3 className="text-lg sm:text-xl font-semibold mb-4 sm:mb-6">Recent Activity</h3>
          <div className="space-y-4">
            {recentActivity.length === 0 ? (
              <p className="text-sm py-8" style={{ color: 'var(--foreground-secondary)' }}>
                No recent activity yet.
              </p>
            ) : recentActivity.map((activity, idx) => (
              <div key={idx} className="flex gap-3">
                <div
                  className={`w-10 h-10 rounded-xl flex items-center justify-center ${
                    activity.type === 'application'
                      ? 'bg-blue-500/20'
                      : activity.type === 'interview'
                      ? 'bg-purple-500/20'
                      : 'bg-cyan-500/20'
                  }`}
                >
                  {activity.type === 'application' && (
                    <FileText className="w-5 h-5 text-blue-400" />
                  )}
                  {activity.type === 'interview' && (
                    <Calendar className="w-5 h-5 text-purple-400" />
                  )}
                  {activity.type === 'offer' && (
                    <Award className="w-5 h-5 text-cyan-400" />
                  )}
                </div>
                <div className="flex-1">
                  <p className="text-sm font-medium">{activity.company}</p>
                  <p className="text-xs" style={{ color: 'var(--foreground-secondary)' }}>{activity.position}</p>
                  <p className="text-xs mt-1" style={{ color: 'var(--foreground-muted)' }}>{activity.time}</p>
                </div>
              </div>
            ))}
          </div>
        </GlassCard>
      </div>

      {/* Quick Actions */}
      <GlassCard className="p-4 sm:p-6">
        <h3 className="text-lg sm:text-xl font-semibold mb-4 sm:mb-6">Quick Actions</h3>
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {[
            { label: 'Analyze Resume', icon: FileText, color: 'blue', path: '/resume-analyzer' },
            { label: 'Find Internships', icon: Briefcase, color: 'purple', path: '/internships' },
            { label: 'Practice Interview', icon: Target, color: 'cyan', path: '/interview-prep' },
          ].map((action, idx) => {
            const Icon = action.icon;
            return (
              <motion.button
                key={idx}
                whileHover={{ scale: 1.05 }}
                whileTap={{ scale: 0.95 }}
                onClick={() => navigate(action.path)}
                className="glass-card p-6 rounded-xl hover:bg-white/5 transition-all flex flex-col items-center gap-3"
              >
                <div
                  className={`p-4 rounded-xl ${
                    action.color === 'blue'
                      ? 'bg-blue-500/20'
                      : action.color === 'purple'
                      ? 'bg-purple-500/20'
                      : 'bg-cyan-500/20'
                  }`}
                >
                  <Icon className="w-6 h-6" />
                </div>
                <span className="text-sm font-medium">{action.label}</span>
              </motion.button>
            );
          })}
        </div>
      </GlassCard>
    </div>
  );
}

