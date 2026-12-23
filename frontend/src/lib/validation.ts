const EMAIL_REGEX =
  /^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$/;

const RECOGNIZED_UNIVERSITY_DOMAINS = [
  'kbtu.kz',
  'nu.edu.kz',
  'sdu.edu.kz',
  'kaznu.kz',
  'satbayev.university',
  'iitu.edu.kz',
  'astanait.edu.kz',
  'narxoz.kz',
  'kimep.kz',
  'kimap.kz',
];

const RECOGNIZED_SUFFIXES = ['.edu', '.edu.kz'];

const COMMON_DOMAIN_TYPOS: Record<string, string> = {
  'kbta.kz': 'kbtu.kz',
  'kbtu.kx': 'kbtu.kz',
  'kbtu.com': 'kbtu.kz',
  'kbtu.ru': 'kbtu.kz',
  'kbt.kz': 'kbtu.kz',
  'ktbu.kz': 'kbtu.kz',
  'kbti.kz': 'kbtu.kz',
  'nu.kz': 'nu.edu.kz',
  'nu.edu.kx': 'nu.edu.kz',
  'sdu.kz': 'sdu.edu.kz',
  'sdu.edu.kx': 'sdu.edu.kz',
  'kaznu.edu': 'kaznu.kz',
  'kazny.kz': 'kaznu.kz',
  'iitu.kz': 'iitu.edu.kz',
  'iitu.edu.kx': 'iitu.edu.kz',
  'astanait.kz': 'astanait.edu.kz',
  'satbaev.university': 'satbayev.university',
  'satbayev.kz': 'satbayev.university',
  'narhoz.kz': 'narxoz.kz',
  'kimep.edu.kz': 'kimep.kz',
};

const PERSONAL_EMAIL_DOMAINS = new Set([
  'gmail.com',
  'googlemail.com',
  'mail.ru',
  'inbox.ru',
  'bk.ru',
  'list.ru',
  'yandex.ru',
  'yandex.kz',
  'ya.ru',
  'yahoo.com',
  'outlook.com',
  'hotmail.com',
  'live.com',
  'icloud.com',
  'me.com',
  'proton.me',
  'protonmail.com',
  'rambler.ru',
]);

function levenshtein(a: string, b: string): number {
  const dp: number[][] = Array.from({ length: a.length + 1 }, () =>
    Array(b.length + 1).fill(0)
  );
  for (let i = 0; i <= a.length; i++) dp[i][0] = i;
  for (let j = 0; j <= b.length; j++) dp[0][j] = j;
  for (let i = 1; i <= a.length; i++) {
    for (let j = 1; j <= b.length; j++) {
      const cost = a[i - 1] === b[j - 1] ? 0 : 1;
      dp[i][j] = Math.min(
        dp[i - 1][j] + 1,
        dp[i][j - 1] + 1,
        dp[i - 1][j - 1] + cost
      );
    }
  }
  return dp[a.length][b.length];
}

function findSuggestedDomain(domain: string): string | null {
  if (COMMON_DOMAIN_TYPOS[domain]) {
    return COMMON_DOMAIN_TYPOS[domain];
  }
  let best: string | null = null;
  let bestDist = Infinity;
  for (const known of RECOGNIZED_UNIVERSITY_DOMAINS) {
    const dist = levenshtein(domain, known);
    const maxLen = Math.max(domain.length, known.length);
    if (dist <= 2 && dist / maxLen <= 0.3 && dist < bestDist) {
      bestDist = dist;
      best = known;
    }
  }
  return best;
}

export interface EmailValidationResult {
  error: string | null;
  suggestedEmail?: string;
  suggestedDomain?: string;
}

export function validateUniversityEmail(rawEmail: string): EmailValidationResult {
  const normalized = rawEmail.trim().toLowerCase();
  if (!normalized) {
    return {
      error:
        'Please enter your university email address (e.g., name@kbtu.kz or name@nu.edu.kz).',
    };
  }
  if (!EMAIL_REGEX.test(normalized)) {
    return {
      error:
        'Please enter a valid university email address (e.g., name@kbtu.kz or name@nu.edu.kz).',
    };
  }

  const [localPart, domain] = normalized.split('@');
  const isAllowed =
    RECOGNIZED_UNIVERSITY_DOMAINS.some(
      (d) => domain === d || domain.endsWith(`.${d}`)
    ) || RECOGNIZED_SUFFIXES.some((suf) => domain.endsWith(suf));

  if (isAllowed) {
    return { error: null };
  }

  if (PERSONAL_EMAIL_DOMAINS.has(domain)) {
    return {
      error: `Personal email domain (@${domain}) is not accepted. Please use an official university student email (e.g., name@kbtu.kz, name@nu.edu.kz, or .edu.kz).`,
    };
  }

  const suggestedDomain = findSuggestedDomain(domain);
  if (suggestedDomain) {
    return {
      error: `Invalid university email domain (@${domain}). Did you mean @${suggestedDomain}? Please use an official student email (e.g., name@kbtu.kz, name@nu.edu.kz, or .edu.kz).`,
      suggestedDomain,
      suggestedEmail: `${localPart}@${suggestedDomain}`,
    };
  }

  return {
    error: `Invalid university email domain (@${domain}). Please use an official student email (e.g., name@kbtu.kz, name@nu.edu.kz, or .edu.kz).`,
  };
}
