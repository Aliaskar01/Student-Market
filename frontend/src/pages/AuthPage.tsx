import React, { useEffect, useState } from 'react';
import { Navigate, useLocation, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  ArrowLeft,
  Check,
  CheckCircle2,
  ExternalLink,
  Eye,
  EyeOff,
  KeyRound,
  Mail,
  RefreshCw,
  ShieldCheck,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { ApiError } from '../lib/api';
import { validateUniversityEmail } from '../lib/validation';

const UNIVERSITY_SUGGESTIONS = [
  'Kazakh-British Technical University (KBTU)',
  'Nazarbayev University (NU)',
  'Suleyman Demirel University (SDU)',
  'Al-Farabi KazNU',
  'IITU',
  'Satbayev University',
  'Astana IT University',
  'Narxoz University',
  'KIMEP University',
];

type AuthMode = 'login' | 'register' | 'reset';

function formatCountdown(totalSeconds: number): string {
  const clamped = Math.max(0, totalSeconds);
  const mins = Math.floor(clamped / 60);
  const secs = clamped % 60;
  return `${String(mins).padStart(2, '0')}:${String(secs).padStart(2, '0')}`;
}

export default function AuthPage({
  initialMode = 'login',
}: {
  initialMode?: AuthMode;
}) {
  const navigate = useNavigate();
  const location = useLocation();
  const {
    isAuthenticated,
    isLoading: authBooting,
    authConfig,
    login,
    requestRegistrationCode,
    verifyRegistrationCode,
    resendRegistrationCode,
    requestPasswordResetCode,
    resendPasswordResetCode,
    confirmPasswordReset,
  } = useAuth();

  const [mode, setMode] = useState<AuthMode>(initialMode);
  const [step, setStep] = useState<'form' | 'verify'>('form');

  const [fullName, setFullName] = useState('');
  const [university, setUniversity] = useState('');
  const [email, setEmail] = useState('');
  const [telegramHandle, setTelegramHandle] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [rememberMe, setRememberMe] = useState(true);
  const [acceptedTerms, setAcceptedTerms] = useState(false);

  const [verificationEmail, setVerificationEmail] = useState('');
  const [otpCode, setOtpCode] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');
  const [codeExpiresIn, setCodeExpiresIn] = useState(0);
  const [resendCooldown, setResendCooldown] = useState(0);
  const [resending, setResending] = useState(false);
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const [showPassword, setShowPassword] = useState(false);
  const [showConfirmPassword, setShowConfirmPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [emailSuggestion, setEmailSuggestion] = useState<string | null>(null);

  useEffect(() => {
    setMode(initialMode);
    setStep('form');
    setError(null);
    setFieldErrors({});
    setEmailSuggestion(null);
    setInfoMessage(null);
    if (initialMode !== 'login') {
      setSuccessMessage(null);
    }
  }, [initialMode]);

  useEffect(() => {
    if (step !== 'verify') return;
    const timer = window.setInterval(() => {
      setCodeExpiresIn((prev) => (prev > 0 ? prev - 1 : 0));
      setResendCooldown((prev) => (prev > 0 ? prev - 1 : 0));
    }, 1000);
    return () => window.clearInterval(timer);
  }, [step]);

  const redirectTo =
    (location.state as { from?: string } | null)?.from || '/';

  if (!authBooting && isAuthenticated) {
    return <Navigate to={redirectTo} replace />;
  }

  const isLogin = mode === 'login';
  const isRegister = mode === 'register';
  const isReset = mode === 'reset';
  const isMailpitMode = authConfig?.smtp_mode === 'mailpit';

  const minPwdLen = authConfig?.password_min_length ?? 8;
  const activePwd = isReset ? newPassword : password;
  const activeConfirmPwd = isReset ? confirmNewPassword : confirmPassword;
  const hasMinLen = activePwd.length >= minPwdLen;
  const hasLetterAndDigit = /[A-Za-z]/.test(activePwd) && /\d/.test(activePwd);
  const passwordsMatch =
    activeConfirmPwd.length > 0 && activePwd === activeConfirmPwd;

  const clearFieldError = (field: string) => {
    setFieldErrors((prev) => {
      if (!prev[field]) return prev;
      const next = { ...prev };
      delete next[field];
      return next;
    });
  };

  const runLiveEmailCheck = (value: string) => {
    if (!isRegister) {
      setEmailSuggestion(null);
      clearFieldError('email');
      return;
    }
    if (!value.trim()) {
      setEmailSuggestion(null);
      clearFieldError('email');
      return;
    }
    const result = validateUniversityEmail(value);
    setEmailSuggestion(result.suggestedEmail || null);
    if (result.error) {
      setFieldErrors((prev) => ({ ...prev, email: result.error! }));
    } else {
      clearFieldError('email');
    }
  };

  const switchMode = (nextMode: AuthMode, keepSuccess = false) => {
    setMode(nextMode);
    setStep('form');
    setError(null);
    setFieldErrors({});
    setEmailSuggestion(null);
    setInfoMessage(null);
    if (!keepSuccess) setSuccessMessage(null);
    const targetPath =
      nextMode === 'login'
        ? '/login'
        : nextMode === 'register'
        ? '/register'
        : '/forgot-password';
    navigate(targetPath, {
      replace: true,
      state: location.state,
    });
  };

  const handleApplySuggestion = (suggested: string) => {
    setEmail(suggested);
    setEmailSuggestion(null);
    clearFieldError('email');
    setError(null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMessage(null);
    setSuccessMessage(null);

    const trimmedEmail = email.trim();
    const nextFieldErrors: Record<string, string> = {};

    if (isLogin) {
      if (!trimmedEmail) {
        nextFieldErrors.email = 'Please enter your university email address.';
      }
      if (!password) {
        nextFieldErrors.password = 'Please enter your password.';
      }
      if (Object.keys(nextFieldErrors).length > 0) {
        setFieldErrors(nextFieldErrors);
        setError(Object.values(nextFieldErrors)[0]);
        return;
      }

      setFieldErrors({});
      setSubmitting(true);
      try {
        await login({
          university_email: trimmedEmail,
          password,
          remember_me: rememberMe,
        });
        navigate(redirectTo, { replace: true });
      } catch (err) {
        if (err instanceof ApiError) {
          setError(err.message);
          if (err.fieldErrors) setFieldErrors(err.fieldErrors);
        } else {
          setError('Unable to reach the server. Please try again.');
        }
      } finally {
        setSubmitting(false);
      }
      return;
    }

    if (isReset) {
      if (!trimmedEmail || !trimmedEmail.includes('@')) {
        const msg =
          'Please enter the university email address linked to your account.';
        setFieldErrors({ email: msg });
        setError(msg);
        return;
      }

      setFieldErrors({});
      setSubmitting(true);
      try {
        const res = await requestPasswordResetCode(trimmedEmail);
        setVerificationEmail(res.email);
        setOtpCode('');
        setNewPassword('');
        setConfirmNewPassword('');
        setCodeExpiresIn(res.expires_in_seconds);
        setResendCooldown(res.resend_cooldown_seconds);
        setInfoMessage(res.message);
        setStep('verify');
      } catch (err) {
        if (err instanceof ApiError) {
          setError(err.message);
          if (err.fieldErrors) setFieldErrors(err.fieldErrors);
        } else {
          setError('Unable to send a reset code right now. Please try again.');
        }
      } finally {
        setSubmitting(false);
      }
      return;
    }

    // Registration validation (client-side instant checks matching backend rules)
    if (fullName.trim().length < 2) {
      nextFieldErrors.full_name = 'Please enter your full name (at least 2 characters).';
    }
    if (university.trim().length < 2) {
      nextFieldErrors.university =
        'Please enter your university name (e.g., KBTU or Nazarbayev University).';
    }

    const emailCheck = validateUniversityEmail(trimmedEmail);
    setEmailSuggestion(emailCheck.suggestedEmail || null);
    if (emailCheck.error) {
      nextFieldErrors.email = emailCheck.error;
    }

    if (!password) {
      nextFieldErrors.password = 'Please create a password.';
    } else if (!hasMinLen) {
      nextFieldErrors.password = `Password must be at least ${minPwdLen} characters long.`;
    } else if (!hasLetterAndDigit) {
      nextFieldErrors.password = 'Password must include at least one letter and one number.';
    }

    if (!confirmPassword) {
      nextFieldErrors.confirm_password = 'Please confirm your password.';
    } else if (password !== confirmPassword) {
      nextFieldErrors.confirm_password =
        'Passwords do not match. Please enter the same password in both fields.';
    }

    if (!acceptedTerms) {
      nextFieldErrors.terms = 'Please agree to the marketplace rules and terms of use.';
    }

    if (Object.keys(nextFieldErrors).length > 0) {
      setFieldErrors(nextFieldErrors);
      setError(Object.values(nextFieldErrors)[0]);
      return;
    }

    setFieldErrors({});
    setSubmitting(true);
    try {
      const res = await requestRegistrationCode({
        full_name: fullName.trim(),
        university_email: trimmedEmail,
        university: university.trim(),
        password,
        confirm_password: confirmPassword,
        telegram_handle: telegramHandle.trim() || undefined,
        remember_me: rememberMe,
      });
      setVerificationEmail(res.email);
      setOtpCode('');
      setCodeExpiresIn(res.expires_in_seconds);
      setResendCooldown(res.resend_cooldown_seconds);
      setInfoMessage(res.message);
      setStep('verify');
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        if (err.fieldErrors) {
          setFieldErrors(err.fieldErrors);
        }
      } else {
        setError('Unable to reach the server. Please try again.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleVerifyRegistrationSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMessage(null);

    const cleanedCode = otpCode.replace(/\s+/g, '');
    if (!/^\d{6}$/.test(cleanedCode)) {
      const msg = 'Please enter the 6-digit numeric verification code sent to your email.';
      setFieldErrors({ code: msg });
      setError(msg);
      return;
    }

    setFieldErrors({});
    setSubmitting(true);
    try {
      await verifyRegistrationCode({
        university_email: verificationEmail,
        code: cleanedCode,
        remember_me: rememberMe,
      });
      navigate(redirectTo, { replace: true });
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        if (err.fieldErrors) {
          setFieldErrors(err.fieldErrors);
        } else {
          setFieldErrors({ code: err.message });
        }
      } else {
        setError('Unable to verify code right now. Please try again.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleConfirmPasswordResetSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setInfoMessage(null);

    const cleanedCode = otpCode.replace(/\s+/g, '');
    const nextFieldErrors: Record<string, string> = {};

    if (!/^\d{6}$/.test(cleanedCode)) {
      nextFieldErrors.code = 'Please enter the 6-digit numeric reset code from your email.';
    }
    if (!newPassword) {
      nextFieldErrors.new_password = 'Please enter a new password.';
    } else if (newPassword.length < minPwdLen) {
      nextFieldErrors.new_password = `Password must be at least ${minPwdLen} characters long.`;
    } else if (!(/[A-Za-z]/.test(newPassword) && /\d/.test(newPassword))) {
      nextFieldErrors.new_password =
        'Password must include at least one letter and one number.';
    }
    if (!confirmNewPassword) {
      nextFieldErrors.confirm_password = 'Please confirm your new password.';
    } else if (newPassword !== confirmNewPassword) {
      nextFieldErrors.confirm_password =
        'Passwords do not match. Please enter the same password in both fields.';
    }

    if (Object.keys(nextFieldErrors).length > 0) {
      setFieldErrors(nextFieldErrors);
      setError(Object.values(nextFieldErrors)[0]);
      return;
    }

    setFieldErrors({});
    setSubmitting(true);
    try {
      const res = await confirmPasswordReset({
        university_email: verificationEmail,
        code: cleanedCode,
        new_password: newPassword,
        confirm_password: confirmNewPassword,
      });
      setEmail(verificationEmail);
      setPassword('');
      setNewPassword('');
      setConfirmNewPassword('');
      setOtpCode('');
      setSuccessMessage(res.message);
      switchMode('login', true);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
        if (err.fieldErrors) {
          setFieldErrors(err.fieldErrors);
        } else {
          setFieldErrors({ code: err.message });
        }
      } else {
        setError('Unable to reset password right now. Please try again.');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleResendCode = async () => {
    if (resendCooldown > 0 || resending) return;
    setError(null);
    setInfoMessage(null);
    setResending(true);
    try {
      const res = isReset
        ? await resendPasswordResetCode(verificationEmail)
        : await resendRegistrationCode(verificationEmail);
      setCodeExpiresIn(res.expires_in_seconds);
      setResendCooldown(res.resend_cooldown_seconds);
      setOtpCode('');
      clearFieldError('code');
      setInfoMessage(res.message);
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError('Could not resend verification code. Please try again.');
      }
    } finally {
      setResending(false);
    }
  };

  const inputBorderClass = (field: string) =>
    fieldErrors[field]
      ? 'border-red-400 bg-red-50/40 focus:border-red-500'
      : 'border-gray-200 focus:border-blue-600';

  const mailpitNotice = isMailpitMode ? (
    <div className="mb-5 p-3.5 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs leading-relaxed">
      <span className="font-bold">Local dev email mode:</span> Emails are captured in{' '}
      <a
        href="http://localhost:8025"
        target="_blank"
        rel="noreferrer"
        className="inline-flex items-center gap-1 font-bold text-blue-700 underline hover:text-blue-800"
      >
        Mailpit (localhost:8025)
        <ExternalLink className="w-3 h-3" />
      </a>{' '}
      instead of external Outlook/Gmail inboxes. To deliver codes to real student inboxes,
      configure <code className="font-mono">SMTP_*</code> in <code className="font-mono">.env</code>.
    </div>
  ) : null;

  return (
    <div className="py-6 sm:py-8">
      <div className="max-w-5xl mx-auto bg-white rounded-3xl shadow-sm border border-gray-100 overflow-hidden flex flex-col md:flex-row md:min-h-[620px]">
        {/* Left Blue Brand Panel */}
        <div className="w-full md:w-5/12 bg-blue-600 p-7 sm:p-10 lg:p-12 flex flex-col justify-center text-white">
          <h2 className="text-lg sm:text-xl font-bold tracking-tight">Student Market</h2>
          <h1 className="text-2xl sm:text-3xl lg:text-4xl font-bold mt-4 md:mt-8 leading-tight">
            Buy and sell within your student community.
          </h1>
          <p className="text-blue-100 mt-4 md:mt-6 text-sm md:text-base leading-relaxed">
            Verified university accounts, focused campus listings, and direct buyer–seller chat — without losing offers in group chats.
          </p>
        </div>

        {/* Right Form Panel */}
        <div className="w-full md:w-7/12 p-6 sm:p-10 md:p-14 flex flex-col justify-center">
          {isRegister && step === 'verify' ? (
            <div className="flex flex-col">
              <div className="inline-flex items-center gap-2 text-xs font-bold text-blue-600 uppercase tracking-wider">
                <Mail className="w-4 h-4" />
                Step 2 of 2 · Email confirmation
              </div>

              <h2 className="text-2xl sm:text-3xl font-bold text-gray-900 mt-2">
                Verify your university email
              </h2>

              <p className="text-sm text-gray-500 mt-2 mb-5 leading-relaxed">
                Enter the 6-digit verification code we sent to{' '}
                <span className="font-bold text-gray-900 break-all">
                  {verificationEmail}
                </span>
                .
              </p>

              {mailpitNotice}

              {infoMessage && !error && (
                <div className="mb-5 p-3.5 rounded-xl bg-blue-50 border border-blue-100 text-blue-800 text-sm flex items-start gap-2.5">
                  <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0" />
                  <span>{infoMessage}</span>
                </div>
              )}

              {error && (
                <div
                  role="alert"
                  className="mb-5 p-3.5 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-start gap-2.5"
                >
                  <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <form
                onSubmit={handleVerifyRegistrationSubmit}
                className="flex flex-col gap-5"
                noValidate
              >
                <div className="flex flex-col gap-1.5">
                  <label
                    htmlFor="otp-code"
                    className="text-sm font-bold text-gray-900 flex items-center justify-between"
                  >
                    <span>6-digit verification code</span>
                    <span
                      className={`text-xs font-semibold ${
                        codeExpiresIn > 0 ? 'text-gray-500' : 'text-red-600'
                      }`}
                    >
                      {codeExpiresIn > 0
                        ? `Expires in ${formatCountdown(codeExpiresIn)}`
                        : 'Code expired'}
                    </span>
                  </label>
                  <input
                    id="otp-code"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    placeholder="000000"
                    value={otpCode}
                    onChange={(e) => {
                      const digitsOnly = e.target.value.replace(/\D/g, '').slice(0, 6);
                      setOtpCode(digitsOnly);
                      clearFieldError('code');
                      if (error) setError(null);
                    }}
                    className={`w-full p-4 rounded-xl border ${inputBorderClass(
                      'code'
                    )} focus:outline-none transition-colors text-center text-2xl sm:text-3xl font-mono font-bold tracking-[0.35em] text-gray-900`}
                  />
                  {fieldErrors.code && (
                    <p className="text-xs text-red-600 font-medium mt-1">
                      {fieldErrors.code}
                    </p>
                  )}
                </div>

                <button
                  type="submit"
                  disabled={submitting || otpCode.length !== 6}
                  className="w-full py-3.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-xl text-sm font-bold transition-colors shadow-sm"
                >
                  {submitting ? 'Verifying & creating account...' : 'Verify & Create Account'}
                </button>

                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pt-2 border-t border-gray-100">
                  <button
                    type="button"
                    onClick={() => {
                      setStep('form');
                      setError(null);
                      setFieldErrors({});
                      setInfoMessage(null);
                    }}
                    className="inline-flex items-center gap-1.5 text-sm font-semibold text-gray-600 hover:text-gray-900"
                  >
                    <ArrowLeft className="w-4 h-4" />
                    Change email
                  </button>

                  <button
                    type="button"
                    onClick={handleResendCode}
                    disabled={resendCooldown > 0 || resending}
                    className="inline-flex items-center gap-1.5 text-sm font-bold text-blue-600 hover:text-blue-700 disabled:text-gray-400 disabled:cursor-not-allowed"
                  >
                    <RefreshCw className={`w-4 h-4 ${resending ? 'animate-spin' : ''}`} />
                    {resending
                      ? 'Sending...'
                      : resendCooldown > 0
                      ? `Resend code (${resendCooldown}s)`
                      : 'Resend code'}
                  </button>
                </div>
              </form>
            </div>
          ) : isReset && step === 'verify' ? (
            <div className="flex flex-col">
              <div className="inline-flex items-center gap-2 text-xs font-bold text-blue-600 uppercase tracking-wider">
                <KeyRound className="w-4 h-4" />
                Step 2 of 2 · Choose a new password
              </div>

              <h2 className="text-2xl sm:text-3xl font-bold text-gray-900 mt-2">
                Enter reset code &amp; new password
              </h2>

              <p className="text-sm text-gray-500 mt-2 mb-5 leading-relaxed">
                We sent a 6-digit password reset code to{' '}
                <span className="font-bold text-gray-900 break-all">
                  {verificationEmail}
                </span>
                .
              </p>

              {mailpitNotice}

              {infoMessage && !error && (
                <div className="mb-5 p-3.5 rounded-xl bg-blue-50 border border-blue-100 text-blue-800 text-sm flex items-start gap-2.5">
                  <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0" />
                  <span>{infoMessage}</span>
                </div>
              )}

              {error && (
                <div
                  role="alert"
                  className="mb-5 p-3.5 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-start gap-2.5"
                >
                  <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <form
                onSubmit={handleConfirmPasswordResetSubmit}
                className="flex flex-col gap-4"
                noValidate
              >
                <div className="flex flex-col gap-1.5">
                  <label
                    htmlFor="reset-otp-code"
                    className="text-sm font-bold text-gray-900 flex items-center justify-between"
                  >
                    <span>6-digit reset code</span>
                    <span
                      className={`text-xs font-semibold ${
                        codeExpiresIn > 0 ? 'text-gray-500' : 'text-red-600'
                      }`}
                    >
                      {codeExpiresIn > 0
                        ? `Expires in ${formatCountdown(codeExpiresIn)}`
                        : 'Code expired'}
                    </span>
                  </label>
                  <input
                    id="reset-otp-code"
                    type="text"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    maxLength={6}
                    placeholder="000000"
                    value={otpCode}
                    onChange={(e) => {
                      const digitsOnly = e.target.value.replace(/\D/g, '').slice(0, 6);
                      setOtpCode(digitsOnly);
                      clearFieldError('code');
                      if (error) setError(null);
                    }}
                    className={`w-full p-3.5 rounded-xl border ${inputBorderClass(
                      'code'
                    )} focus:outline-none transition-colors text-center text-2xl font-mono font-bold tracking-[0.35em] text-gray-900`}
                  />
                  {fieldErrors.code && (
                    <span className="text-xs text-red-600 font-medium">
                      {fieldErrors.code}
                    </span>
                  )}
                </div>

                <div className="flex flex-col gap-1.5">
                  <label htmlFor="reset-new-password" className="text-sm font-bold text-gray-900">
                    New password
                  </label>
                  <div className="relative">
                    <input
                      id="reset-new-password"
                      type={showPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      placeholder="At least 8 characters, letter & number"
                      value={newPassword}
                      onChange={(e) => {
                        setNewPassword(e.target.value);
                        clearFieldError('new_password');
                      }}
                      required
                      className={`w-full p-3.5 pr-11 rounded-xl border ${inputBorderClass(
                        'new_password'
                      )} focus:outline-none transition-colors text-base sm:text-sm text-gray-900`}
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword((prev) => !prev)}
                      aria-label={showPassword ? 'Hide password' : 'Show password'}
                      className="absolute right-3 top-1/2 -translate-y-1/2 p-1 text-gray-400 hover:text-gray-700"
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                  {fieldErrors.new_password && (
                    <span className="text-xs text-red-600 font-medium">
                      {fieldErrors.new_password}
                    </span>
                  )}
                  {newPassword.length > 0 && (
                    <div className="flex flex-wrap gap-3 mt-1 text-xs">
                      <span
                        className={`inline-flex items-center gap-1 ${
                          hasMinLen ? 'text-green-600 font-medium' : 'text-gray-400'
                        }`}
                      >
                        <Check className="w-3.5 h-3.5" /> {minPwdLen}+ characters
                      </span>
                      <span
                        className={`inline-flex items-center gap-1 ${
                          hasLetterAndDigit ? 'text-green-600 font-medium' : 'text-gray-400'
                        }`}
                      >
                        <Check className="w-3.5 h-3.5" /> Letter &amp; number
                      </span>
                    </div>
                  )}
                </div>

                <div className="flex flex-col gap-1.5">
                  <label
                    htmlFor="reset-confirm-password"
                    className="text-sm font-bold text-gray-900"
                  >
                    Confirm new password
                  </label>
                  <div className="relative">
                    <input
                      id="reset-confirm-password"
                      type={showConfirmPassword ? 'text' : 'password'}
                      autoComplete="new-password"
                      placeholder="Repeat new password"
                      value={confirmNewPassword}
                      onChange={(e) => {
                        setConfirmNewPassword(e.target.value);
                        clearFieldError('confirm_password');
                      }}
                      required
                      className={`w-full p-3.5 pr-11 rounded-xl border ${inputBorderClass(
                        'confirm_password'
                      )} focus:outline-none transition-colors text-base sm:text-sm text-gray-900`}
                    />
                    <button
                      type="button"
                      onClick={() => setShowConfirmPassword((prev) => !prev)}
                      aria-label={showConfirmPassword ? 'Hide password' : 'Show password'}
                      className="absolute right-3 top-1/2 -translate-y-1/2 p-1 text-gray-400 hover:text-gray-700"
                    >
                      {showConfirmPassword ? (
                        <EyeOff className="w-4 h-4" />
                      ) : (
                        <Eye className="w-4 h-4" />
                      )}
                    </button>
                  </div>
                  {fieldErrors.confirm_password ? (
                    <span className="text-xs text-red-600 font-medium">
                      {fieldErrors.confirm_password}
                    </span>
                  ) : (
                    confirmNewPassword.length > 0 &&
                    !passwordsMatch && (
                      <span className="text-xs text-red-600 font-medium">
                        Passwords do not match.
                      </span>
                    )
                  )}
                </div>

                <button
                  type="submit"
                  disabled={submitting || otpCode.length !== 6}
                  className="w-full py-3.5 mt-1 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-xl text-sm font-bold transition-colors shadow-sm"
                >
                  {submitting ? 'Resetting password...' : 'Reset password'}
                </button>

                <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3 pt-2 border-t border-gray-100">
                  <button
                    type="button"
                    onClick={() => {
                      setStep('form');
                      setError(null);
                      setFieldErrors({});
                      setInfoMessage(null);
                    }}
                    className="inline-flex items-center gap-1.5 text-sm font-semibold text-gray-600 hover:text-gray-900"
                  >
                    <ArrowLeft className="w-4 h-4" />
                    Change email
                  </button>

                  <button
                    type="button"
                    onClick={handleResendCode}
                    disabled={resendCooldown > 0 || resending}
                    className="inline-flex items-center gap-1.5 text-sm font-bold text-blue-600 hover:text-blue-700 disabled:text-gray-400 disabled:cursor-not-allowed"
                  >
                    <RefreshCw className={`w-4 h-4 ${resending ? 'animate-spin' : ''}`} />
                    {resending
                      ? 'Sending...'
                      : resendCooldown > 0
                      ? `Resend code (${resendCooldown}s)`
                      : 'Resend code'}
                  </button>
                </div>
              </form>
            </div>
          ) : (
            <>
              <span className="text-xs font-bold text-blue-600 uppercase tracking-wider">
                {isLogin
                  ? 'Welcome back'
                  : isReset
                  ? 'Account recovery'
                  : 'Student-only marketplace'}
              </span>

              <h2 className="text-2xl sm:text-3xl font-bold text-gray-900 mt-2">
                {isLogin
                  ? 'Sign in to Student Market'
                  : isReset
                  ? 'Reset your password'
                  : 'Create your student account'}
              </h2>

              <p className="text-sm text-gray-500 mt-2 mb-6">
                {isLogin
                  ? 'Sign in with your verified university email and password to buy, sell, and chat.'
                  : isReset
                  ? 'Enter your university email address and we will send a 6-digit password reset code.'
                  : 'Register with your official university email — we will send a 6-digit approval code.'}
              </p>

              {successMessage && !error && (
                <div className="mb-5 p-3.5 rounded-xl bg-green-50 border border-green-200 text-green-700 text-sm flex items-start gap-2.5">
                  <CheckCircle2 className="w-4 h-4 mt-0.5 shrink-0" />
                  <span>{successMessage}</span>
                </div>
              )}

              {error && (
                <div
                  role="alert"
                  className="mb-5 p-3.5 rounded-xl bg-red-50 border border-red-200 text-red-700 text-sm flex items-start gap-2.5"
                >
                  <AlertCircle className="w-4 h-4 mt-0.5 shrink-0" />
                  <span>{error}</span>
                </div>
              )}

              <form onSubmit={handleSubmit} className="flex flex-col gap-4" noValidate>
                {isRegister && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                    <div className="flex flex-col gap-1.5">
                      <label htmlFor="full-name" className="text-sm font-bold text-gray-900">
                        Full name
                      </label>
                      <input
                        id="full-name"
                        type="text"
                        autoComplete="name"
                        placeholder="Aibar Khamitov"
                        value={fullName}
                        onChange={(e) => {
                          setFullName(e.target.value);
                          clearFieldError('full_name');
                        }}
                        required
                        className={`p-3.5 rounded-xl border ${inputBorderClass(
                          'full_name'
                        )} focus:outline-none transition-colors text-base sm:text-sm text-gray-900`}
                      />
                      {fieldErrors.full_name && (
                        <span className="text-xs text-red-600 font-medium">
                          {fieldErrors.full_name}
                        </span>
                      )}
                    </div>

                    <div className="flex flex-col gap-1.5">
                      <label htmlFor="university" className="text-sm font-bold text-gray-900">
                        University
                      </label>
                      <input
                        id="university"
                        type="text"
                        list="university-list"
                        placeholder="e.g. KBTU"
                        value={university}
                        onChange={(e) => {
                          setUniversity(e.target.value);
                          clearFieldError('university');
                        }}
                        required
                        className={`p-3.5 rounded-xl border ${inputBorderClass(
                          'university'
                        )} focus:outline-none transition-colors text-base sm:text-sm text-gray-900`}
                      />
                      <datalist id="university-list">
                        {UNIVERSITY_SUGGESTIONS.map((u) => (
                          <option key={u} value={u} />
                        ))}
                      </datalist>
                      {fieldErrors.university && (
                        <span className="text-xs text-red-600 font-medium">
                          {fieldErrors.university}
                        </span>
                      )}
                    </div>
                  </div>
                )}

                <div className="flex flex-col gap-1.5">
                  <label htmlFor="auth-email" className="text-sm font-bold text-gray-900">
                    University email
                  </label>
                  <input
                    id="auth-email"
                    type="email"
                    autoComplete="email"
                    inputMode="email"
                    placeholder="name@kbtu.kz"
                    value={email}
                    onChange={(e) => {
                      const val = e.target.value;
                      setEmail(val);
                      if (fieldErrors.email) {
                        runLiveEmailCheck(val);
                      } else {
                        setEmailSuggestion(null);
                      }
                    }}
                    onBlur={(e) => runLiveEmailCheck(e.target.value)}
                    required
                    className={`p-3.5 rounded-xl border ${inputBorderClass(
                      'email'
                    )} focus:outline-none transition-colors text-base sm:text-sm text-gray-900`}
                  />
                  {isRegister && !fieldErrors.email && (
                    <span className="text-xs text-gray-500">
                      Accepted formats: <code className="font-mono text-gray-700">name@kbtu.kz</code>,{' '}
                      <code className="font-mono text-gray-700">name@nu.edu.kz</code>, or any{' '}
                      <code className="font-mono text-gray-700">.edu</code> /{' '}
                      <code className="font-mono text-gray-700">.edu.kz</code> student address.
                    </span>
                  )}
                  {fieldErrors.email && (
                    <div className="flex flex-col gap-1.5 mt-0.5">
                      <span className="text-xs text-red-600 font-medium leading-relaxed">
                        {fieldErrors.email}
                      </span>
                      {emailSuggestion && (
                        <button
                          type="button"
                          onClick={() => handleApplySuggestion(emailSuggestion)}
                          className="self-start px-2.5 py-1 rounded-lg bg-blue-50 hover:bg-blue-100 text-blue-700 text-xs font-bold transition-colors"
                        >
                          Use {emailSuggestion}
                        </button>
                      )}
                    </div>
                  )}
                </div>

                {isRegister && (
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor="telegram-handle" className="text-sm font-bold text-gray-900">
                      Telegram username{' '}
                      <span className="text-gray-400 font-normal">(optional)</span>
                    </label>
                    <input
                      id="telegram-handle"
                      type="text"
                      placeholder="@username (optional contact)"
                      value={telegramHandle}
                      onChange={(e) => {
                        setTelegramHandle(e.target.value);
                        clearFieldError('telegram_handle');
                      }}
                      className={`p-3.5 rounded-xl border ${inputBorderClass(
                        'telegram_handle'
                      )} focus:outline-none transition-colors text-base sm:text-sm text-gray-900`}
                    />
                    {fieldErrors.telegram_handle && (
                      <span className="text-xs text-red-600 font-medium">
                        {fieldErrors.telegram_handle}
                      </span>
                    )}
                  </div>
                )}

                {!isReset && (
                  <div className="flex flex-col gap-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <label htmlFor="auth-password" className="text-sm font-bold text-gray-900">
                        Password
                      </label>
                      {isLogin && (
                        <button
                          type="button"
                          onClick={() => switchMode('reset')}
                          className="text-xs font-bold text-blue-600 hover:underline"
                        >
                          Forgot password?
                        </button>
                      )}
                    </div>
                    <div className="relative">
                      <input
                        id="auth-password"
                        type={showPassword ? 'text' : 'password'}
                        autoComplete={isLogin ? 'current-password' : 'new-password'}
                        placeholder="••••••••"
                        value={password}
                        onChange={(e) => {
                          setPassword(e.target.value);
                          clearFieldError('password');
                        }}
                        required
                        className={`w-full p-3.5 pr-11 rounded-xl border ${inputBorderClass(
                          'password'
                        )} focus:outline-none transition-colors text-base sm:text-sm text-gray-900`}
                      />
                      <button
                        type="button"
                        onClick={() => setShowPassword((prev) => !prev)}
                        aria-label={showPassword ? 'Hide password' : 'Show password'}
                        className="absolute right-3 top-1/2 -translate-y-1/2 p-1 text-gray-400 hover:text-gray-700"
                      >
                        {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                      </button>
                    </div>

                    {fieldErrors.password && (
                      <span className="text-xs text-red-600 font-medium">
                        {fieldErrors.password}
                      </span>
                    )}

                    {isRegister && password.length > 0 && (
                      <div className="flex flex-wrap gap-3 mt-1 text-xs">
                        <span
                          className={`inline-flex items-center gap-1 ${
                            hasMinLen ? 'text-green-600 font-medium' : 'text-gray-400'
                          }`}
                        >
                          <Check className="w-3.5 h-3.5" /> {minPwdLen}+ characters
                        </span>
                        <span
                          className={`inline-flex items-center gap-1 ${
                            hasLetterAndDigit ? 'text-green-600 font-medium' : 'text-gray-400'
                          }`}
                        >
                          <Check className="w-3.5 h-3.5" /> Letter &amp; number
                        </span>
                      </div>
                    )}
                  </div>
                )}

                {isRegister && (
                  <div className="flex flex-col gap-1.5">
                    <label htmlFor="confirm-password" className="text-sm font-bold text-gray-900">
                      Confirm password
                    </label>
                    <div className="relative">
                      <input
                        id="confirm-password"
                        type={showConfirmPassword ? 'text' : 'password'}
                        autoComplete="new-password"
                        placeholder="Repeat password"
                        value={confirmPassword}
                        onChange={(e) => {
                          setConfirmPassword(e.target.value);
                          clearFieldError('confirm_password');
                        }}
                        required
                        className={`w-full p-3.5 pr-11 rounded-xl border ${inputBorderClass(
                          'confirm_password'
                        )} focus:outline-none transition-colors text-base sm:text-sm text-gray-900`}
                      />
                      <button
                        type="button"
                        onClick={() => setShowConfirmPassword((prev) => !prev)}
                        aria-label={showConfirmPassword ? 'Hide password' : 'Show password'}
                        className="absolute right-3 top-1/2 -translate-y-1/2 p-1 text-gray-400 hover:text-gray-700"
                      >
                        {showConfirmPassword ? (
                          <EyeOff className="w-4 h-4" />
                        ) : (
                          <Eye className="w-4 h-4" />
                        )}
                      </button>
                    </div>
                    {fieldErrors.confirm_password ? (
                      <span className="text-xs text-red-600 font-medium">
                        {fieldErrors.confirm_password}
                      </span>
                    ) : (
                      confirmPassword.length > 0 &&
                      !passwordsMatch && (
                        <span className="text-xs text-red-600 font-medium">
                          Passwords do not match.
                        </span>
                      )
                    )}
                  </div>
                )}

                {!isReset && (
                  <div className="flex flex-col gap-2.5 mt-1">
                    <label className="flex items-center gap-2.5 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={rememberMe}
                        onChange={(e) => setRememberMe(e.target.checked)}
                        className="w-4 h-4 rounded border-gray-300 text-blue-600 focus:ring-blue-600"
                      />
                      <span className="text-sm text-gray-600">Keep me signed in on this device</span>
                    </label>

                    {isRegister && (
                      <div className="flex flex-col gap-1">
                        <label className="flex items-center gap-2.5 cursor-pointer select-none">
                          <input
                            type="checkbox"
                            checked={acceptedTerms}
                            onChange={(e) => {
                              setAcceptedTerms(e.target.checked);
                              clearFieldError('terms');
                            }}
                            required
                            className="w-4 h-4 rounded border-gray-300 text-blue-600 focus:ring-blue-600"
                          />
                          <span className="text-sm text-gray-600">
                            I agree to the marketplace rules and terms of use
                          </span>
                        </label>
                        {fieldErrors.terms && (
                          <span className="text-xs text-red-600 font-medium">
                            {fieldErrors.terms}
                          </span>
                        )}
                      </div>
                    )}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full py-3.5 mt-2 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-xl text-sm font-bold transition-colors shadow-sm"
                >
                  {submitting
                    ? isLogin
                      ? 'Signing in...'
                      : isReset
                      ? 'Sending reset code...'
                      : 'Sending verification code...'
                    : isLogin
                    ? 'Sign in'
                    : isReset
                    ? 'Send reset code'
                    : 'Send verification code'}
                </button>

                {authConfig?.provider === 'keycloak' && (
                  <p className="inline-flex items-center justify-center gap-1.5 text-xs text-gray-400 mt-1">
                    <ShieldCheck className="w-3.5 h-3.5 text-blue-500" />
                    Secured with Keycloak &amp; verified university email
                  </p>
                )}
              </form>

              <div className="mt-6 text-sm text-gray-500">
                {isReset ? (
                  <button
                    type="button"
                    onClick={() => switchMode('login')}
                    className="inline-flex items-center gap-1.5 font-bold text-blue-600 hover:underline"
                  >
                    <ArrowLeft className="w-4 h-4" />
                    Back to sign in
                  </button>
                ) : (
                  <>
                    {isLogin ? 'New here? ' : 'Already have an account? '}
                    <button
                      type="button"
                      onClick={() => switchMode(isLogin ? 'register' : 'login')}
                      className="font-bold text-blue-600 hover:underline"
                    >
                      {isLogin ? 'Create student account' : 'Sign in'}
                    </button>
                  </>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
