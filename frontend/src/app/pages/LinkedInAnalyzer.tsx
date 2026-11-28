import { useState } from 'react';
import { GlassCard } from '../components/GlassCard';
import { motion } from 'motion/react';
import {
  Linkedin,
  TrendingUp,
  CheckCircle2,
  AlertCircle,
  Zap,
  RefreshCw,
  Info,
} from 'lucide-react';
import { linkedinService } from '../lib/services';
import {
  hasAnalyzableLinkedInContent,
  parseLinkedInProfile,
} from '../utils/linkedinParser';

// The backend requires at least 20 characters of combined structured content.
const MIN_PROFILE_LENGTH = 20;

export function LinkedInAnalyzer() {
  const [analyzed, setAnalyzed] = useState(false);
  const [analyzing, setAnalyzing] = useState(false);
  const [profileText, setProfileText] = useState('');
  const [error, setError] = useState('');
  const [parsedSections, setParsedSections] = useState<{
    headline: boolean;
    about: boolean;
    experience: boolean;
    skills: boolean;
    education: boolean;
  } | null>(null);
  const [profileScore, setProfileScore] = useState({
    overall: 0,
    headline: 0,
    summary: 0,
    experience: 0,
    skills: 0,
    photo: 0,
  });
  const [suggestions, setSuggestions] = useState<{ type: string; category: string; text: string }[]>([]);
  const [improvements, setImprovements] = useState<{ title: string; description: string; impact: string }[]>([]);
  const [optimizedSummary, setOptimizedSummary] = useState('');
  const [activeAction, setActiveAction] = useState<number | null>(null);

  // Preview which sections were detected as user types
  const handleTextChange = (value: string) => {
    setProfileText(value);
    setError('');
    if (value.trim().length >= MIN_PROFILE_LENGTH) {
      const parsed = parseLinkedInProfile(value);
      setParsedSections({
        headline: parsed.available.headline,
        about: parsed.available.about,
        experience: parsed.available.experience,
        skills: parsed.available.skills,
        education: parsed.available.education,
      });
    } else {
      setParsedSections(null);
    }
  };

  const handleAnalyze = async () => {
    setError('');
    const trimmed = profileText.trim();
    if (!trimmed || trimmed.length < MIN_PROFILE_LENGTH) {
      setError(`Please paste more LinkedIn profile text (at least ${MIN_PROFILE_LENGTH} characters)`);
      return;
    }

    // Parse only explicitly labelled sections. Unlabelled text is not assigned
    // to a field because doing so would fabricate the profile structure.
    const parsed = parseLinkedInProfile(profileText);
    if (!hasAnalyzableLinkedInContent(parsed)) {
      setError('Add at least one labelled LinkedIn section, such as About, Experience, Skills, Projects, or Education.');
      return;
    }

    setAnalyzing(true);
    try {
      const payload = parsed.profile;

      const data = await linkedinService.analyze(payload);
      applyReportData(data);
      setAnalyzed(true);
    } catch (err: any) {
      setError(err?.response?.data?.detail || 'Analysis failed. Please try again.');
    }
    setAnalyzing(false);
  };

  const applyReportData = (data: any) => {
    const breakdown = data.score_breakdown || {};
    setProfileScore({
      overall: data.profile_score || 0,
      headline: breakdown.headline || 0,
      summary: breakdown.about || 0,
      experience: breakdown.experience || 0,
      skills: breakdown.skills || 0,
      photo: breakdown.photo || 0,
    });

    // Map improvement_priority to suggestions
    const priorities = data.improvement_priority || [];
    setSuggestions(
      priorities.slice(0, 5).map((s: string, idx: number) => ({
        type: idx < 2 ? 'warning' : 'success',
        category: idx === 0 ? 'Priority' : idx === 1 ? 'Action' : 'Tip',
        text: s,
      }))
    );

    // Build improvement actions from real backend data
    const skillsToAdd = (data.skills_optimization?.add || []).slice(0, 5);
    const reorderSkills = (data.skills_optimization?.reorder || []).slice(0, 3);
    const headlineVariant = data.headline_variants?.keyword_rich || '';
    const newImprovements: { title: string; description: string; impact: string }[] = [];

    if (skillsToAdd.length > 0) {
      newImprovements.push({
        title: 'Add Missing Skills',
        description: `Add these skills to your profile: ${skillsToAdd.join(', ')}`,
        impact: 'High',
      });
    } else if ((data.gap_analysis?.missing_skills || []).length > 0) {
      const missing = (data.gap_analysis.missing_skills as string[]).slice(0, 5);
      newImprovements.push({
        title: 'Add Missing Skills',
        description: `Consider adding: ${missing.join(', ')}`,
        impact: 'High',
      });
    }

    if (headlineVariant) {
      newImprovements.push({
        title: 'Optimize Headline',
        description: headlineVariant,
        impact: 'High',
      });
    }

    if (data.about_section) {
      newImprovements.push({
        title: 'Improve About Section',
        description: 'Your About section has been rewritten by AI. Click to see and copy the new version.',
        impact: 'Medium',
      });
    }

    if (reorderSkills.length > 0) {
      newImprovements.push({
        title: 'Reorder Skills',
        description: `Move these skills to the top: ${reorderSkills.join(', ')}`,
        impact: 'Medium',
      });
    }

    // Always show at least one item
    if (newImprovements.length === 0) {
      newImprovements.push({
        title: 'Review Your Profile',
        description: 'Check the insights above for specific recommendations.',
        impact: 'Medium',
      });
    }

    setImprovements(newImprovements);
    setOptimizedSummary(data.about_section || '');
  };

  const handleClear = () => {
    setAnalyzed(false);
    setProfileText('');
    setParsedSections(null);
    setProfileScore({ overall: 0, headline: 0, summary: 0, experience: 0, skills: 0, photo: 0 });
    setSuggestions([]);
    setImprovements([]);
    setOptimizedSummary('');
    setActiveAction(null);
    setError('');
  };

  const scoreEntries = [
    { key: 'overall', label: 'Overall' },
    { key: 'headline', label: 'Headline' },
    { key: 'summary', label: 'Summary' },
    { key: 'experience', label: 'Experience' },
    { key: 'skills', label: 'Skills' },
    { key: 'photo', label: 'Photo' },
  ] as const;

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-4xl font-bold mb-2 gradient-text">
          LinkedIn Profile Analyzer
        </h1>
        <p className="text-white/60">
          Optimize your LinkedIn presence with AI insights
        </p>
      </div>

      {/* Input Section */}
      <GlassCard gradient="blue">
        <div className="flex items-start gap-4 mb-6">
          <div className="p-3 bg-blue-500/20 rounded-xl">
            <Linkedin className="w-6 h-6 text-blue-400" />
          </div>
          <div className="flex-1">
            <h2 className="text-xl font-semibold mb-1">Analyze Your LinkedIn Profile</h2>
            <p className="text-sm" style={{ color: 'var(--foreground-secondary)' }}>
              Copy your LinkedIn profile content and paste it below for AI-powered analysis
            </p>
          </div>
        </div>

        {/* Step instructions */}
        <div className="grid grid-cols-3 gap-4 mb-6">
          {[
            { step: '1', text: 'Open your LinkedIn profile in browser' },
            { step: '2', text: 'Select all text (Ctrl+A) and copy (Ctrl+C)' },
            { step: '3', text: 'Paste below and click Analyze' },
          ].map((item) => (
            <div key={item.step} className="glass-card p-3 rounded-xl flex items-start gap-3">
              <div className="w-6 h-6 rounded-full bg-blue-500/30 text-blue-400 text-xs flex items-center justify-center font-bold flex-shrink-0">
                {item.step}
              </div>
              <p className="text-xs" style={{ color: 'var(--foreground-secondary)' }}>{item.text}</p>
            </div>
          ))}
        </div>

        {/* Paste area */}
        <textarea
          value={profileText}
          onChange={(e) => handleTextChange(e.target.value)}
          placeholder="Paste your LinkedIn profile text here..."
          className="w-full bg-white/5 border border-white/10 rounded-xl p-4 text-sm focus:outline-none focus:border-blue-500/50 resize-none mb-4"
          rows={8}
        />

        {/* Section detection preview */}
        {parsedSections && (
          <div className="mb-4 p-3 bg-white/5 rounded-xl border border-white/10">
            <div className="flex items-center gap-2 mb-2">
              <Info className="w-4 h-4 text-blue-400" />
              <span className="text-xs font-medium text-blue-400">Sections detected in pasted text</span>
            </div>
            <div className="flex flex-wrap gap-2">
              {(Object.entries(parsedSections) as [string, boolean][]).map(([section, found]) => (
                <span
                  key={section}
                  className={`text-xs px-2 py-1 rounded-full ${
                    found
                      ? 'bg-green-500/20 text-green-400 border border-green-500/30'
                      : 'bg-white/5 text-white/30 border border-white/10'
                  }`}
                >
                  {found ? '✓' : '–'} {section.charAt(0).toUpperCase() + section.slice(1)}
                </span>
              ))}
            </div>
            {!parsedSections.experience && !parsedSections.skills && (
              <p className="text-xs text-yellow-400 mt-2">
                Only labelled sections are sent for analysis. Add Experience and Skills headings for a more accurate report.
              </p>
            )}
          </div>
        )}

        {error && (
          <p className="text-red-400 text-sm mb-4 flex items-center gap-2">
            <AlertCircle className="w-4 h-4" /> {error}
          </p>
        )}

        <div className="flex items-center gap-4">
          <motion.button
            whileHover={{ scale: 1.02 }}
            whileTap={{ scale: 0.98 }}
            onClick={handleAnalyze}
            disabled={analyzing || profileText.trim().length < MIN_PROFILE_LENGTH}
            className="bg-gradient-to-r from-blue-500 to-purple-500 px-6 py-3 rounded-xl text-sm font-medium disabled:opacity-50 flex items-center gap-2"
          >
            {analyzing ? (
              <><RefreshCw className="w-4 h-4 animate-spin" /> Analyzing...</>
            ) : (
              <><Zap className="w-4 h-4" /> Analyze Profile</>
            )}
          </motion.button>
          {analyzed && (
            <motion.button
              whileHover={{ scale: 1.02 }}
              onClick={handleClear}
              className="glass-card px-4 py-3 rounded-xl text-sm text-white/60 hover:text-white flex items-center gap-2"
            >
              <RefreshCw className="w-4 h-4" /> Clear & Re-analyze
            </motion.button>
          )}
        </div>
      </GlassCard>

      {analyzed && (
        <>
          {/* Profile Score */}
          <GlassCard>
            <h3 className="text-xl font-semibold mb-6">Profile Score</h3>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-6">
              {scoreEntries.map(({ key, label }) => {
                const value = profileScore[key];
                return (
                  <div key={key} className="text-center">
                    <div
                      className={`w-20 h-20 mx-auto rounded-full flex items-center justify-center mb-3 ${
                        value >= 80
                          ? 'bg-green-500/20 border-2 border-green-500/30'
                          : value >= 50
                          ? 'bg-blue-500/20 border-2 border-blue-500/30'
                          : value > 0
                          ? 'bg-yellow-500/20 border-2 border-yellow-500/30'
                          : 'bg-white/5 border-2 border-white/10'
                      }`}
                    >
                      {value > 0 ? (
                        <span className="text-2xl font-bold">{value}</span>
                      ) : (
                        <span className="text-sm text-white/30">N/A</span>
                      )}
                    </div>
                    <p className="text-sm text-white/60">{label}</p>
                  </div>
                );
              })}
            </div>
          </GlassCard>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* Profile Insights */}
            <GlassCard className="lg:col-span-2">
              <h3 className="text-xl font-semibold mb-6">Profile Insights</h3>
              {suggestions.length === 0 ? (
                <p className="text-sm py-6 text-center" style={{ color: 'var(--foreground-secondary)' }}>
                  No specific insights available for this profile.
                </p>
              ) : (
                <div className="space-y-3">
                  {suggestions.map((suggestion, idx) => (
                    <div
                      key={idx}
                      className={`flex items-start gap-3 p-4 rounded-xl ${
                        suggestion.type === 'success'
                          ? 'bg-green-500/10 border border-green-500/20'
                          : 'bg-yellow-500/10 border border-yellow-500/20'
                      }`}
                    >
                      {suggestion.type === 'success' ? (
                        <CheckCircle2 className="w-5 h-5 text-green-400 mt-0.5 flex-shrink-0" />
                      ) : (
                        <AlertCircle className="w-5 h-5 text-yellow-400 mt-0.5 flex-shrink-0" />
                      )}
                      <div className="flex-1">
                        <p className="text-sm font-medium mb-1">{suggestion.category}</p>
                        <p className="text-sm text-white/80">{suggestion.text}</p>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </GlassCard>

            {/* Network Stats */}
            <div className="space-y-6">
              <GlassCard>
                <h3 className="text-xl font-semibold mb-4">Network Stats</h3>
                <div className="space-y-3">
                  <div className="glass-card p-3 rounded-xl flex items-center justify-between">
                    <span className="text-sm text-white/60">Connections</span>
                    <span className="text-sm font-medium text-white/40">Check LinkedIn</span>
                  </div>
                  <div className="glass-card p-3 rounded-xl flex items-center justify-between">
                    <span className="text-sm text-white/60">Profile Views</span>
                    <span className="text-sm font-medium text-white/40">Check LinkedIn</span>
                  </div>
                  <p className="text-xs text-white/30 text-center mt-2">
                    Live stats require LinkedIn API access
                  </p>
                </div>
              </GlassCard>

              <GlassCard gradient="purple">
                <div className="flex items-start gap-3 mb-3">
                  <TrendingUp className="w-5 h-5 text-purple-400 mt-0.5" />
                  <div>
                    <h4 className="font-medium text-sm mb-1">Profile Strength</h4>
                    <p className="text-xs text-white/60">
                      Overall score: {profileScore.overall > 0 ? `${profileScore.overall}/100` : 'Not scored'}
                    </p>
                  </div>
                </div>
                {profileScore.overall > 0 && (
                  <div className="h-1 bg-white/5 rounded-full overflow-hidden">
                    <motion.div
                      initial={{ width: 0 }}
                      animate={{ width: `${profileScore.overall}%` }}
                      transition={{ duration: 1 }}
                      className="h-full bg-gradient-to-r from-purple-500 to-cyan-500 rounded-full"
                    />
                  </div>
                )}
              </GlassCard>
            </div>
          </div>

          {/* AI Optimized Summary — only shown when backend provided one */}
          {optimizedSummary && (
            <GlassCard>
              <h3 className="text-xl font-semibold mb-4 flex items-center gap-2">
                <Zap className="w-5 h-5 text-cyan-400" />
                AI Optimized About Section
              </h3>
              <p className="text-white/80 text-sm leading-relaxed whitespace-pre-wrap">{optimizedSummary}</p>
              <button
                onClick={() => navigator.clipboard.writeText(optimizedSummary)}
                className="mt-4 text-xs text-blue-400 hover:text-blue-300 underline"
              >
                Copy to clipboard
              </button>
            </GlassCard>
          )}

          {/* Action Items — only shown when backend provided data */}
          {improvements.length > 0 && (
            <GlassCard>
              <h3 className="text-xl font-semibold mb-6">Recommended Actions</h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {improvements.map((item, idx) => (
                  <div
                    key={idx}
                    className="glass-card p-4 rounded-xl hover:bg-white/5 transition-colors"
                  >
                    <div className="flex items-start justify-between mb-3">
                      <h4 className="font-medium">{item.title}</h4>
                      <span
                        className={`text-xs px-2 py-1 rounded ${
                          item.impact === 'High'
                            ? 'bg-red-500/20 text-red-400'
                            : 'bg-yellow-500/20 text-yellow-400'
                        }`}
                      >
                        {item.impact} Impact
                      </span>
                    </div>
                    <p className="text-sm text-white/60 mb-3">{item.description}</p>
                    <motion.button
                      whileHover={{ scale: 1.02 }}
                      whileTap={{ scale: 0.98 }}
                      onClick={() => setActiveAction(activeAction === idx ? null : idx)}
                      className="w-full glass-card py-2 rounded-lg text-sm hover:bg-white/10 transition-colors"
                    >
                      {activeAction === idx ? 'Hide' : 'How to do this'}
                    </motion.button>
                    {activeAction === idx && (
                      <div className="mt-3 p-3 bg-blue-500/10 rounded-xl text-xs text-white/70 space-y-1">
                        {item.title === 'Add Missing Skills' && (
                          <>
                            <p className="text-blue-400 font-medium mb-2">How to add skills on LinkedIn:</p>
                            <p>1. Go to your LinkedIn profile</p>
                            <p>2. Click "Add profile section"</p>
                            <p>3. Select "Skills" → add each skill listed above</p>
                          </>
                        )}
                        {item.title === 'Optimize Headline' && (
                          <>
                            <p className="text-blue-400 font-medium mb-2">Suggested headline:</p>
                            <p className="text-white/90 font-medium">{item.description}</p>
                            <p className="mt-2">1. Go to your profile → click the pencil icon</p>
                            <p>2. Update your headline with the text above</p>
                          </>
                        )}
                        {item.title === 'Improve About Section' && (
                          <>
                            <p className="text-blue-400 font-medium mb-2">Your AI-optimized About section is ready!</p>
                            <p>Scroll up to "AI Optimized About Section" and click "Copy to clipboard"</p>
                            <p className="mt-1">Then paste it in your LinkedIn About section.</p>
                          </>
                        )}
                        {item.title === 'Reorder Skills' && (
                          <>
                            <p className="text-blue-400 font-medium mb-2">Reorder your skills:</p>
                            <p>{item.description}</p>
                            <p className="mt-1">Go to Skills section → drag most relevant skills to the top</p>
                          </>
                        )}
                        {!['Add Missing Skills', 'Optimize Headline', 'Improve About Section', 'Reorder Skills'].includes(item.title) && (
                          <p>Review the recommendation above and apply changes to your LinkedIn profile.</p>
                        )}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </GlassCard>
          )}

          {/* Content Creation prompt */}
          <GlassCard gradient="cyan">
            <div className="flex items-start gap-4">
              <div className="p-3 bg-cyan-500/20 rounded-xl">
                <Zap className="w-6 h-6 text-cyan-400" />
              </div>
              <div className="flex-1">
                <h3 className="text-xl font-semibold mb-2">Create LinkedIn Content</h3>
                <p className="text-white/60 mb-4">
                  Share your work, projects, and learnings to boost your profile visibility
                </p>
                <div className="flex gap-3">
                  <motion.button
                    whileHover={{ scale: 1.02 }}
                    whileTap={{ scale: 0.98 }}
                    onClick={() => window.open('https://www.linkedin.com/post/new/', '_blank')}
                    className="bg-gradient-to-r from-blue-500 to-purple-500 px-6 py-2 rounded-xl text-sm font-medium"
                  >
                    Create LinkedIn Post
                  </motion.button>
                  <motion.button
                    whileHover={{ scale: 1.02 }}
                    whileTap={{ scale: 0.98 }}
                    onClick={() => window.open('https://www.linkedin.com/in/', '_blank')}
                    className="glass-card px-6 py-2 rounded-xl text-sm font-medium"
                  >
                    View My Profile
                  </motion.button>
                </div>
              </div>
            </div>
          </GlassCard>
        </>
      )}
    </div>
  );
}
