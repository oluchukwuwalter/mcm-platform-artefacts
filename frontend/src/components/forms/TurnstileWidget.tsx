"use client";

import { Turnstile } from "@marsidev/react-turnstile";

interface TurnstileWidgetProps {
  onTokenChange: (token: string) => void;
  resetKey?: number;
}

export default function TurnstileWidget({
  onTokenChange,
  resetKey = 0,
}: TurnstileWidgetProps) {
  const siteKey = process.env.NEXT_PUBLIC_TURNSTILE_SITE_KEY;

  if (!siteKey) {
    return (
      <div className="alert alert-danger small">
        CAPTCHA configuration is missing. Please contact the administrator.
      </div>
    );
  }

  return (
    <div className="my-3">
      <Turnstile
        key={resetKey}
        siteKey={siteKey}
        onSuccess={(token) => onTokenChange(token)}
        onExpire={() => onTokenChange("")}
        onError={() => onTokenChange("")}
      />
    </div>
  );
}