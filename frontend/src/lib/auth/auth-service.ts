import { apiRequest } from "@/lib/api/client";

import {
  saveAuthSession,
  getAccessToken,
  getRefreshToken,
  clearAuthSession,
  type ApplicantUser,
  type AuthTokens,
} from "@/lib/auth/auth";

interface AuthResponse {
  detail: string;
  user: ApplicantUser;
  tokens: AuthTokens;
}

interface RegistrationResponse extends AuthResponse {
  selection: {
    reference: string;
    status: string;
  };
}

interface OTPResponse {
  detail: string;
  email: string;
  selection_reference?: string;
}

interface ProfileResponse {
  detail: string;
  user: ApplicantUser;
}

export interface OTPRequestPayload {
  email: string;
  selection_reference: string;
  captcha_token: string;
}

export interface OTPVerificationPayload extends OTPRequestPayload {
  otp: string;
}

export interface RegistrationPayload {
  email: string;
  selection_reference: string;
  captcha_token: string;
  first_name: string;
  last_name: string;
  password: string;
  password_confirm: string;
}

export interface LoginPayload {
  email: string;
  password: string;
}
export interface PasswordResetRequestPayload {
  email: string;
}

export interface PasswordResetVerificationPayload {
  email: string;
  otp: string;
}

export interface PasswordResetCompletionPayload {
  email: string;
  password: string;
  password_confirm: string;
}

export async function requestRegistrationOTP(
  payload: OTPRequestPayload
): Promise<OTPResponse> {
  return apiRequest<OTPResponse>(
    "accounts/register/request-otp/",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function verifyRegistrationOTP(
  payload: OTPVerificationPayload
): Promise<OTPResponse> {
  return apiRequest<OTPResponse>(
    "accounts/register/verify-otp/",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function completeRegistration(
  payload: RegistrationPayload
): Promise<RegistrationResponse> {
  const response = await apiRequest<RegistrationResponse>(
    "accounts/register/complete/",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );

  saveAuthSession({
    user: response.user,
    tokens: response.tokens,
  });

  return response;
}

export async function loginApplicant(
  payload: LoginPayload
): Promise<AuthResponse> {
  const response = await apiRequest<AuthResponse>(
    "accounts/login/",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );

  saveAuthSession({
    user: response.user,
    tokens: response.tokens,
  });

  return response;
}

export async function getApplicantProfile(): Promise<ApplicantUser> {
  const accessToken = getAccessToken();

  if (!accessToken) {
    throw new Error("Your session has expired. Please log in again.");
  }

  const response = await apiRequest<ProfileResponse>(
    "accounts/me/",
    {
      method: "GET",
      accessToken,
    }
  );

  return response.user;
}

export async function logoutApplicant(): Promise<void> {
  const accessToken = getAccessToken();
  const refreshToken = getRefreshToken();

  try {
    if (accessToken && refreshToken) {
      await apiRequest<{ detail: string }>(
        "accounts/logout/",
        {
          method: "POST",
          accessToken,
          body: JSON.stringify({
            refresh: refreshToken,
          }),
        }
      );
    }
  } finally {
    clearAuthSession();
  }
}

export async function requestPasswordResetOTP(
  payload: PasswordResetRequestPayload
): Promise<OTPResponse> {
  return apiRequest<OTPResponse>(
    "accounts/password-reset/request-otp/",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function verifyPasswordResetOTP(
  payload: PasswordResetVerificationPayload
): Promise<OTPResponse> {
  return apiRequest<OTPResponse>(
    "accounts/password-reset/verify-otp/",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function completePasswordReset(
  payload: PasswordResetCompletionPayload
): Promise<{ detail: string }> {
  return apiRequest<{ detail: string }>(
    "accounts/password-reset/complete/",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}