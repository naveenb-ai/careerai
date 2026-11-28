export interface LinkedInProfileInput {
  headline: string;
  about: string;
  experience: string[];
  skills: string[];
  projects: string[];
  education: string;
  /** Pasted text cannot reliably establish whether a profile photo exists. */
  has_photo: boolean;
}

export interface LinkedInSectionAvailability {
  headline: boolean;
  about: boolean;
  experience: boolean;
  skills: boolean;
  projects: boolean;
  education: boolean;
  photo: false;
}

export interface ParsedLinkedInProfile {
  profile: LinkedInProfileInput;
  available: LinkedInSectionAvailability;
}

type SectionName = Exclude<keyof LinkedInSectionAvailability, 'photo'>;

const SECTION_LABELS: Record<SectionName, string[]> = {
  headline: ['headline'],
  about: ['about', 'summary'],
  experience: ['experience', 'work experience', 'professional experience'],
  skills: ['skills', 'technical skills', 'core skills'],
  projects: ['projects', 'project'],
  education: ['education'],
};

const ALL_SECTION_LABELS = new Set(Object.values(SECTION_LABELS).flat());

function normalizeLine(line: string): string {
  return line.trim().replace(/^[•·▪◦\-*]\s*/, '').replace(/\s+/g, ' ');
}

function sectionForHeader(line: string): SectionName | null {
  const normalized = normalizeLine(line).replace(/:$/, '').toLowerCase();
  for (const [section, labels] of Object.entries(SECTION_LABELS) as [SectionName, string[]][]) {
    if (labels.includes(normalized)) {
      return section;
    }
  }
  return null;
}

function isSectionHeader(line: string): boolean {
  return ALL_SECTION_LABELS.has(normalizeLine(line).replace(/:$/, '').toLowerCase());
}

function collectSections(text: string): Map<SectionName, string[]> {
  const sections = new Map<SectionName, string[]>();
  let currentSection: SectionName | null = null;

  for (const rawLine of text.split(/\r?\n/)) {
    const line = normalizeLine(rawLine);
    if (!line) {
      continue;
    }

    const header = sectionForHeader(line);
    if (header) {
      currentSection = header;
      if (!sections.has(header)) {
        sections.set(header, []);
      }
      continue;
    }

    // Do not infer a section from arbitrary text. Only lines below a clear
    // LinkedIn section heading are used as structured profile fields.
    if (currentSection && !isSectionHeader(line)) {
      sections.get(currentSection)?.push(line);
    }
  }

  return sections;
}

function limitedUnique(values: string[], maximum: number, maximumLength = 300): string[] {
  const seen = new Set<string>();
  const results: string[] = [];

  for (const value of values) {
    const normalized = normalizeLine(value);
    const key = normalized.toLocaleLowerCase();
    if (!normalized || normalized.length > maximumLength || seen.has(key)) {
      continue;
    }
    seen.add(key);
    results.push(normalized);
    if (results.length === maximum) {
      break;
    }
  }

  return results;
}

function parseSkills(lines: string[]): string[] {
  const entries = lines.flatMap((line) =>
    line
      .split(/[,;|•·]/)
      .map(normalizeLine)
      .filter((skill) => skill.length > 0 && skill.length <= 80)
  );
  return limitedUnique(entries, 20, 80);
}

/**
 * Converts explicitly labelled LinkedIn sections into the existing API contract.
 * It intentionally leaves unlabelled data empty rather than guessing its meaning.
 */
export function parseLinkedInProfile(text: string): ParsedLinkedInProfile {
  const sections = collectSections(text);
  const headline = limitedUnique(sections.get('headline') ?? [], 1, 220)[0] ?? '';
  const about = (sections.get('about') ?? []).join(' ').slice(0, 3_000).trim();
  const experience = limitedUnique(sections.get('experience') ?? [], 10);
  const skills = parseSkills(sections.get('skills') ?? []);
  const projects = limitedUnique(sections.get('projects') ?? [], 5);
  const education = (sections.get('education') ?? []).join(' ').slice(0, 500).trim();

  return {
    profile: {
      headline,
      about,
      experience,
      skills,
      projects,
      education,
      // A text paste contains no reliable visual evidence of a profile photo.
      has_photo: false,
    },
    available: {
      headline: Boolean(headline),
      about: Boolean(about),
      experience: experience.length > 0,
      skills: skills.length > 0,
      projects: projects.length > 0,
      education: Boolean(education),
      photo: false,
    },
  };
}

/** Returns true only when the paste includes enough labelled content for the API. */
export function hasAnalyzableLinkedInContent(parsed: ParsedLinkedInProfile): boolean {
  const { profile } = parsed;
  const combinedLength = [
    profile.headline,
    profile.about,
    profile.education,
    ...profile.experience,
    ...profile.skills,
    ...profile.projects,
  ].join(' ').trim().length;

  return combinedLength >= 20;
}
