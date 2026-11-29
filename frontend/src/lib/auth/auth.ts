export interface ApplicantUser {
  id: string;
  email: string;
  first_name: string;
  last_name: string;
  email_verified?: boolean;
  date_joined?: string;
  created_at?: string;
}

export interface AuthTokens {
  access: string;
  refresh: string;
}

export interface AuthSession {
  user: ApplicantUser;
  tokens: AuthTokens;
}

const ACCESS_TOKEN_KEY = "mcm_access_token";
const REFRESH_TOKEN_KEY = "mcm_refresh_token";
const APPLICANT_KEY = "mcm_applicant";

function isBrowser(): boolean {
  return typeof window !== "undefined";
}

export function saveAuthSession(session: AuthSession): void {
  if (!isBrowser()) return;

  sessionStorage.setItem(ACCESS_TOKEN_KEY, session.tokens.access);
  sessionStorage.setItem(REFRESH_TOKEN_KEY, session.tokens.refresh);
  sessionStorage.setItem(
    APPLICANT_KEY,
    JSON.stringify(session.user)
  );
}

export function getAccessToken(): string | null {
  if (!isBrowser()) return null;

  return sessionStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
  if (!isBrowser()) return null;

  return sessionStorage.getItem(REFRESH_TOKEN_KEY);
}

export function getApplicant(): ApplicantUser | null {
  if (!isBrowser()) return null;

  const storedUser = sessionStorage.getItem(APPLICANT_KEY);

  if (!storedUser) return null;

  try {
    return JSON.parse(storedUser) as ApplicantUser;
  } catch {
    clearAuthSession();
    return null;
  }
}

export function isAuthenticated(): boolean {
  return Boolean(getAccessToken());
}

export function clearAuthSession(): void {
  if (!isBrowser()) return;

  sessionStorage.removeItem(ACCESS_TOKEN_KEY);
  sessionStorage.removeItem(REFRESH_TOKEN_KEY);
  sessionStorage.removeItem(APPLICANT_KEY);
}

export function updateAccessToken(accessToken: string): void {
  if (!isBrowser()) return;

  sessionStorage.setItem(ACCESS_TOKEN_KEY, accessToken);
}